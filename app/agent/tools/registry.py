"""Araç çerçevesi (SD-05/C): kayıt defteri, şema doğrulama ve kimlik enjeksiyonu.

Her araç modülü NAME, DESCRIPTION, INPUT_SCHEMA ve run(args, *, business_id,
customer_id, conversation_id) tanımlar ve aşağıdaki _MODULLER listesine eklenir.

En önemli kural: işletme, müşteri ve konuşma kimliğini sunucu verir, model
vermez. execute() kimlikleri yalnızca kendi anahtar kelime argümanlarından
(oturumdan) alır. Model argümanlarına business_id gibi bir alan koysa bile
şemada olmadığı için atılır; araç onu hiç görmez.

Sonuç her zaman _result biçimindedir: {"ok", "data", "message"}. Hata, şema
uyumsuzluğu ya da araçtaki beklenmeyen istisna uygulamayı düşürmez; modele
hata sonucu olarak döner. Araç veritabanı hatası verirse oturum geri alınır
(yarım kalan yazma sonraki adımı bozmasın); çağıran kendi kayıtlarını
execute'tan önce commit etmelidir (loop.py öyle yapar).
"""
import logging
from dataclasses import dataclass
from typing import Callable

from ...extensions import db
from . import create_ticket, order_status
from ._result import error

log = logging.getLogger(__name__)

from . import cancel_order, estimate_price, prepare_order, search_knowledge, suggest_products  # noqa: E402

# Sıra modele gösterim sırasıdır.
_MODULLER = (order_status, create_ticket, estimate_price, search_knowledge,
             suggest_products, prepare_order, cancel_order)

# Modelin asla belirleyemeyeceği alanlar: sunucu verir.
SUNUCU_KIMLIKLERI = frozenset({"business_id", "customer_id", "conversation_id"})

_KAPALI = "Bu işlem bu işletmede kullanılamıyor."
_BEKLENMEYEN = "İşlem şu an yapılamadı. Lütfen biraz sonra tekrar deneyin."


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict
    run: Callable
    # İsteğe bağlı: describe(business_id) -> açıklamaya eklenecek işletmeye özel metin
    # (ör. estimate_price fiyat kurallarının adlarını ekler).
    describe: Callable = None

    def spec(self, business_id=None):
        """LLM istemcisine (llm.py) verilecek tanım."""
        aciklama = self.description
        if self.describe is not None and business_id is not None:
            ek = self.describe(business_id)
            if ek:
                aciklama = f"{aciklama} {ek}"
        return {"name": self.name, "description": aciklama, "input_schema": self.input_schema}


def _kayit(moduller):
    defter = {}
    for modul in moduller:
        sema = modul.INPUT_SCHEMA
        alanlar = set(sema.get("properties", {}))
        if alanlar & SUNUCU_KIMLIKLERI:  # kimlik alanı modele açılamaz
            raise ValueError(f"{modul.NAME} şemasında sunucu kimliği var: "
                             f"{sorted(alanlar & SUNUCU_KIMLIKLERI)}")
        defter[modul.NAME] = Tool(modul.NAME, modul.DESCRIPTION, sema, modul.run,
                                  getattr(modul, "describe", None))
    return defter


REGISTRY = _kayit(_MODULLER)


def enabled_tools(business, registry=None):
    """İşletmenin açık bıraktığı araçlar. Kapalı araçlar modele hiç gösterilmez."""
    registry = REGISTRY if registry is None else registry
    acik = set(business.enabled_tools or ())
    return [arac for ad, arac in registry.items() if ad in acik]


def tool_specs(business, registry=None):
    return [arac.spec(business.id) for arac in enabled_tools(business, registry)]


# --- Şema doğrulama -------------------------------------------------------
# Araç şemalarında kullanılan JSON Schema alt kümesi: object/properties/required,
# string/integer/number/boolean/object, enum, minLength/maxLength, minimum/maximum.

_TUR_ADI = {"string": "metin", "integer": "tam sayı", "number": "sayı", "boolean": "evet/hayır",
            "object": "nesne"}


def _deger_dogrula(ad, deger, sema):
    """(temiz_deger, hata_metni)"""
    tur = sema.get("type")
    if tur == "string":
        if not isinstance(deger, str):
            return None, f"{ad} {_TUR_ADI[tur]} olmalı"
        if len(deger) < sema.get("minLength", 0):
            return None, f"{ad} boş olamaz"
        if "maxLength" in sema and len(deger) > sema["maxLength"]:
            return None, f"{ad} en fazla {sema['maxLength']} karakter olabilir"
    elif tur == "integer":
        # Bazı modeller 500 yerine 500.0 gönderir; tam değerse kabul edilir.
        if isinstance(deger, float) and deger.is_integer():
            deger = int(deger)
        if isinstance(deger, bool) or not isinstance(deger, int):
            return None, f"{ad} {_TUR_ADI[tur]} olmalı"
    elif tur == "number":
        if isinstance(deger, bool) or not isinstance(deger, (int, float)):
            return None, f"{ad} {_TUR_ADI[tur]} olmalı"
        if deger != deger or deger in (float("inf"), float("-inf")):  # NaN, sonsuz
            return None, f"{ad} geçerli bir sayı olmalı"
    elif tur == "boolean":
        if not isinstance(deger, bool):
            return None, f"{ad} {_TUR_ADI[tur]} olmalı"
    elif tur == "object":
        # İç alanları aracın kendisi doğrular (ör. estimate_price values).
        if not isinstance(deger, dict):
            return None, f"{ad} {_TUR_ADI[tur]} olmalı"
    if "enum" in sema and deger not in sema["enum"]:
        return None, f"{ad} şunlardan biri olmalı: {', '.join(map(str, sema['enum']))}"
    if "minimum" in sema and deger < sema["minimum"]:
        return None, f"{ad} en az {sema['minimum']} olmalı"
    if "maximum" in sema and deger > sema["maximum"]:
        return None, f"{ad} en fazla {sema['maximum']} olabilir"
    return deger, None


def validate_args(schema, args):
    """Model argümanlarını şemaya göre doğrular: (temiz_argümanlar, hatalar).

    Şemada olmayan alanlar (business_id dahil) atılır; değeri null olan isteğe
    bağlı alanlar yok sayılır. Hata yoksa hatalar boş listedir.
    """
    if not isinstance(args, dict):
        return {}, ["argümanlar bir nesne olmalı"]
    ozellikler = schema.get("properties", {})
    temiz, hatalar = {}, []
    for ad, deger in args.items():
        if ad not in ozellikler or deger is None:
            continue
        deger, hata = _deger_dogrula(ad, deger, ozellikler[ad])
        if hata:
            hatalar.append(hata)
        else:
            temiz[ad] = deger
    for ad in schema.get("required", ()):
        if ad not in temiz and not any(h.startswith(f"{ad} ") for h in hatalar):
            hatalar.append(f"{ad} gerekli")
    return temiz, hatalar


# --- Çalıştırma -----------------------------------------------------------

def _sonuc_gecerli(sonuc):
    return (isinstance(sonuc, dict) and isinstance(sonuc.get("ok"), bool)
            and isinstance(sonuc.get("message", ""), str)
            and (sonuc.get("data") is None or isinstance(sonuc.get("data"), dict)))


def execute(name, args, *, business, customer_id, conversation_id, registry=None):
    """Aracı çalıştırır ve tek biçimli sonuç döndürür; asla istisna fırlatmaz.

    business: oturumdaki işletme (Business). customer_id ve conversation_id
    sunucudan gelir. args modelden gelir ve yalnızca şemadaki alanlar araca geçer.
    """
    registry = REGISTRY if registry is None else registry
    arac = next((a for a in enabled_tools(business, registry) if a.name == name), None)
    if arac is None:
        log.warning("Kapalı ya da bilinmeyen araç istendi: %r (işletme %s)", name, business.id)
        return error(_KAPALI)

    if isinstance(args, dict) and SUNUCU_KIMLIKLERI & set(args):
        # Kimlik denemesi yok sayılır; içerik log'a yazılmaz.
        log.warning("Model %s argümanlarında kimlik alanı gönderdi, yok sayıldı: %s",
                    name, sorted(SUNUCU_KIMLIKLERI & set(args)))
    temiz, hatalar = validate_args(arac.input_schema, args)
    if hatalar:
        return error("Geçersiz argüman: " + "; ".join(hatalar) + ".")

    business_id = business.id  # geri almadan sonra nesne yeniden yüklenmek zorunda kalmasın
    try:
        sonuc = arac.run(temiz, business_id=business_id, customer_id=customer_id,
                         conversation_id=conversation_id)
    except Exception as hata:  # araç hatası sohbeti düşürmez
        # SD-12/C: LLM hataları "llm", araç hataları "arac" kategorisiyle loglanır.
        log.exception("Hata kategorisi arac: %s beklenmeyen hata verdi: %s (işletme %s)",
                      name, type(hata).__name__, business_id)
        # Yarım kalan yazma (ör. flush sırasında IntegrityError) oturumu
        # "geri alınmalı" durumunda bırakır; geri alınmazsa sonraki adım 500 olur.
        db.session.rollback()
        return error(_BEKLENMEYEN)
    if not _sonuc_gecerli(sonuc):
        log.error("Hata kategorisi arac: %s beklenmeyen biçimde sonuç döndürdü (işletme %s)",
                  name, business_id)
        return error(_BEKLENMEYEN)
    return {"ok": sonuc["ok"], "data": sonuc.get("data"), "message": sonuc.get("message", "")}
