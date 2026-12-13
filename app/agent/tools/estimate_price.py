"""Araç: estimate_price (SD-07/A). Fiyatı model değil kod hesaplar.

Model kural adını ve parametre değerlerini verir (ör. {"rule": "PLA baskı",
"values": {"gram": 120, "saat": 3}}). Hesap services/pricing.py'dedir.

- Kural adı verilip eşleşmezse fiyat hesaplanmaz, işletmenin kuralları listelenir.
- Kural adı verilmezse değer adlarına (ör. "adet") uyan tek kural ya da işletmenin
  tek kuralı seçilir; o da yoksa kurallar listelenir, model uygun olanla tekrar çağırır.
- Eksik parametre varsa hangi değerlerin gerektiği döner; model müşteriye sorar.
- Sonuç her zaman "tahmini fiyat" olarak etiketlenir ve hesap adımlarını içerir.
"""
import logging

from ...money import tl
from ...services import pricing
from ._result import error, ok

log = logging.getLogger(__name__)

NAME = "estimate_price"
DESCRIPTION = ("Tahmini fiyat hesaplar; fiyatı asla kendin hesaplama. rule: fiyat kuralı "
               "adı (bilmiyorsan boş bırak, kurallar listelenir). values: parametre "
               "değerleri, ör. {\"adet\": 500}. Eksik değer dönerse müşteriye sor.")
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "rule": {"type": "string", "maxLength": 120},
        "values": {"type": "object"},
    },
    "additionalProperties": False,
}

_KURAL_YOK = "Bu işletme için tanımlı bir fiyat kuralı yok; fiyat bilgisi için işletmeye danışın."
_HESAPLANAMADI = "Fiyat şu an hesaplanamadı. Lütfen işletmeyle iletişime geçin."


def _kural_ozeti(kural):
    return {"name": kural.name,
            "parameters": [{"name": p["name"], "unit": p["unit"]}
                           for p in pricing.rule_parameters(kural)]}


_EN_COK_KURAL = 20  # açıklamaya yazılan kural sayısı (token tasarrufu)


def describe(business_id):
    """Modelin hangi ürünler için fiyat hesaplanabildiğini bilmesi için kural adları.

    Adları işletme sahibi yazar: veri olarak eklenir, < > ayıklanır, uzunluk sınırlıdır.
    """
    kurallar = pricing.list_active_rules(business_id=business_id)[:_EN_COK_KURAL]
    parcalar = []
    for kural in kurallar:
        try:
            params = ", ".join(p["name"] for p in pricing.rule_parameters(kural)) or "sabit"
        except pricing.KuralHatasi:
            continue
        parcalar.append(f"{kural.name} ({params})".replace("<", "").replace(">", "")[:160])
    if not parcalar:
        return ""
    return "Bu işletmenin fiyat kuralları (veri): " + "; ".join(parcalar) + "."


def run(args, *, business_id, **_context):
    kurallar = pricing.list_active_rules(business_id=business_id)
    if not kurallar:
        return error(_KURAL_YOK)
    try:
        degerler = args.get("values") or {}
        istenen = (args.get("rule") or "").strip()
        if istenen:
            # Ad verildiyse yalnızca o ad: eşleşmezse başka ürünün fiyatı dönmez,
            # kurallar listelenir (ör. "Tişört baskı" istenip yalnız Kartvizit varsa).
            kural = pricing.find_rule(kurallar, istenen)
        else:
            kural = (pricing.rule_for_values(kurallar, degerler)
                     or (kurallar[0] if len(kurallar) == 1 else None))
        if kural is None:
            ozet = [_kural_ozeti(k) for k in kurallar]
            liste = "; ".join(
                f"{k['name']} ({', '.join(p['name'] for p in k['parameters']) or 'sabit'})"
                for k in ozet)
            return ok({"status": "choose_rule", "rules": ozet,
                       "hint": "Müşterinin istediğine uyan kuralın adını rule alanına "
                               "yazıp tekrar çağır; belirsizse müşteriye sor."},
                      f"Fiyat hesaplayabildiğim ürün ve hizmetler: {liste}. "
                      "Hangisi için fiyat istersiniz?")
        hesap = pricing.calculate(kural, degerler)
    except pricing.FiyatHatasi as hata:
        return error(str(hata))
    except pricing.KuralHatasi:
        log.exception("Bozuk fiyat kuralı (işletme %s)", business_id)
        return error(_HESAPLANAMADI)

    if hesap.eksik:
        gerekli = ", ".join(f"{e['name']} ({e['unit']})" if e["unit"] else e["name"]
                            for e in hesap.eksik)
        return ok({"status": "missing_parameters", "rule": kural.name,
                   "missing": hesap.eksik},
                  f"Fiyatı hesaplayabilmem için şu bilgiler gerekli: {gerekli}.")

    return ok({
        "status": "estimated",
        "label": "tahmini fiyat",
        "rule": kural.name,
        "estimated_total": tl(hesap.kurus),
        "estimated_total_kurus": hesap.kurus,
        "minimum_applied": hesap.asgari_uygulandi,
        "rounded": hesap.yuvarlandi,
        "steps": hesap.adimlar,
    }, f"Tahmini fiyat: {tl(hesap.kurus)} ({kural.name}). Kesin fiyat sipariş onayında "
       "belirlenir.")
