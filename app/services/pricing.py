"""Fiyat kuralı motoru (SD-07/A). Fiyatı yapay zekâ değil bu kod hesaplar.

Üç kural tipi (docs/db-schema.md "pricing_rules"):
- fixed:    base_kurus
- per_unit: miktar x katsayı (parameters içinde tek parametre)
- linear:   base_kurus + Σ(parametre x katsayı), ör. gram ve saat

Sonuç min_kurus'tan küçükse asgari tutar uygulanır; rounding_kurus doluysa bu
adıma yukarı yuvarlanır. eval/exec yok, formül ayrıştırıcı yok: yalnızca bu yapı.
Tüm hesap Decimal ile kuruş cinsinden yapılır.
"""
import re
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

from ..extensions import db
from ..models import PricingRule
from ..money import tl
from ._scope import require_id

EN_BUYUK_DEGER = Decimal(1_000_000)  # tek parametre (adet, gram, saat...) üst sınırı
EN_BUYUK_TUTAR_KURUS = 10_000_000_000  # 100 milyon TL: üstü hata sayılır


class FiyatHatasi(ValueError):
    """Müşteriye gösterilebilir hesap hatası (negatif, aşırı büyük, geçersiz değer)."""


class KuralHatasi(ValueError):
    """İşletmenin kaydettiği kural bozuk (programlama ya da veri hatası)."""


@dataclass
class Hesap:
    kurus: int = 0
    adimlar: list = field(default_factory=list)
    eksik: list = field(default_factory=list)  # [{"name", "unit"}]
    asgari_uygulandi: bool = False
    yuvarlandi: bool = False


def normalize(metin):
    """Türkçe büyük/küçük harf duyarsız karşılaştırma için; _ ve - boşluk sayılır."""
    metin = (metin or "").replace("I", "ı").replace("İ", "i").lower()
    return " ".join(metin.replace("_", " ").replace("-", " ").split())


def list_active_rules(*, business_id):
    """İşletmenin satıştaki fiyat kuralları, ada göre sıralı."""
    business_id = require_id(business_id, "business_id")
    return (
        db.session.query(PricingRule)
        .filter(PricingRule.business_id == business_id, PricingRule.is_active.is_(True))
        .order_by(PricingRule.name, PricingRule.id)
        .all()
    )


def find_rule(rules, ad):
    """Ada göre kural: önce tam eşleşme, sonra tek bir kısmi eşleşme; yoksa None."""
    aranan = normalize(ad)
    if not aranan:
        return None
    tam = [k for k in rules if normalize(k.name) == aranan]
    if tam:
        return tam[0]
    kismi = [k for k in rules if aranan in normalize(k.name) or normalize(k.name) in aranan]
    return kismi[0] if len(kismi) == 1 else None


def rule_for_values(rules, degerler):
    """Kural adı verilmediyse, verilen değer adlarının hepsini kullanan tek kural.

    Ör. {"adet": 500} yalnızca "adet" parametreli kurala, {"gram", "saat"} PLA
    baskıya uyar. Birden fazla kural uyarsa ya da hiçbiri uymazsa None.
    """
    if not isinstance(degerler, dict) or not degerler:
        return None
    adlar = {normalize(str(k)) for k in degerler}
    uyan = []
    for kural in rules:
        try:
            params = {normalize(p["name"]) for p in rule_parameters(kural)}
        except KuralHatasi:
            continue
        if params and adlar <= params:
            uyan.append(kural)
    return uyan[0] if len(uyan) == 1 else None


def rule_parameters(rule):
    """Kuralın parametre tanımları; bozuksa KuralHatasi."""
    params = rule.parameters or []
    if not isinstance(params, list):
        raise KuralHatasi(f"{rule.name}: parameters liste değil")
    temiz = []
    for p in params:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not p["name"]:
            raise KuralHatasi(f"{rule.name}: parametre adı yok")
        katsayi = p.get("coefficient_kurus")
        if isinstance(katsayi, bool) or not isinstance(katsayi, int) or katsayi < 0:
            raise KuralHatasi(f"{rule.name}: {p['name']} katsayısı geçersiz")
        temiz.append({"name": p["name"], "unit": str(p.get("unit") or ""),
                      "coefficient_kurus": katsayi})
    if rule.rule_type == "per_unit" and len(temiz) != 1:
        raise KuralHatasi(f"{rule.name}: per_unit tek parametre ister")
    if rule.rule_type not in ("fixed", "per_unit", "linear"):
        raise KuralHatasi(f"{rule.name}: bilinmeyen kural tipi {rule.rule_type!r}")
    return [] if rule.rule_type == "fixed" else temiz


_BINLIK = re.compile(r"\d{1,3}(\.\d{3})+(,\d+)?")   # 1.000 / 12.500,75
_ONDALIK = re.compile(r"\d+([.,]\d+)?")              # 1000 / 2,5 / 2.5


def _metinden_sayi(ad, metin):
    """Türkçe yazımı çözer: "1.000" bin, "2,5" iki buçuk. Belirsizse reddeder."""
    metin = metin.strip().replace(" ", "")
    if metin.startswith("-"):
        raise FiyatHatasi(f"{ad} negatif olamaz.")
    if _BINLIK.fullmatch(metin):
        return metin.replace(".", "").replace(",", ".")
    if _ONDALIK.fullmatch(metin):
        return metin.replace(",", ".")
    if metin.lower() in ("nan", "inf", "infinity"):
        raise FiyatHatasi(f"{ad} geçerli bir sayı olmalı.")
    raise FiyatHatasi(f"{ad} sayı olmalı (ör. 500 ya da 2,5).")


def _sayi(ad, deger):
    if isinstance(deger, bool) or not isinstance(deger, (int, float, str, Decimal)):
        raise FiyatHatasi(f"{ad} sayı olmalı.")
    metin = _metinden_sayi(ad, deger) if isinstance(deger, str) else str(deger)
    try:
        sayi = Decimal(metin)
    except InvalidOperation as hata:
        raise FiyatHatasi(f"{ad} sayı olmalı.") from hata
    if not sayi.is_finite():
        raise FiyatHatasi(f"{ad} geçerli bir sayı olmalı.")
    if sayi < 0:
        raise FiyatHatasi(f"{ad} negatif olamaz.")
    if sayi > EN_BUYUK_DEGER:
        raise FiyatHatasi(f"{ad} çok büyük (en fazla {EN_BUYUK_DEGER:,}).".replace(",", "."))
    return sayi


def _degerleri_eslestir(params, degerler):
    """Kural parametre adlarını Türkçe duyarsız eşleştirir: {ad: değer}."""
    degerler = degerler if isinstance(degerler, dict) else {}
    normal = {normalize(str(k)): v for k, v in degerler.items()}
    return {p["name"]: normal.get(normalize(p["name"])) for p in params}


def calculate(rule, degerler):
    """Kural ve parametre değerlerinden tahmini fiyat. Eksik parametre varsa
    Hesap.eksik dolu döner ve tutar hesaplanmaz. Geçersiz değerde FiyatHatasi."""
    params = rule_parameters(rule)
    eslesen = _degerleri_eslestir(params, degerler)
    hesap = Hesap()
    hesap.eksik = [{"name": p["name"], "unit": p["unit"]} for p in params
                   if eslesen[p["name"]] is None]
    if hesap.eksik:
        return hesap

    # per_unit yalnızca miktar x birim fiyattır; temel ücret fixed ve linear içindir.
    toplam = Decimal(0 if rule.rule_type == "per_unit" else rule.base_kurus or 0)
    if toplam:
        hesap.adimlar.append(f"Temel ücret: {tl(int(toplam))}")
    for p in params:
        deger = _sayi(p["name"], eslesen[p["name"]])
        if rule.rule_type == "per_unit" and deger == 0:
            raise FiyatHatasi(f"{p['name']} sıfırdan büyük olmalı.")
        tutar = (deger * p["coefficient_kurus"]).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        toplam += tutar
        birim = f" {p['unit']}" if p["unit"] else ""
        hesap.adimlar.append(f"{p['name']}: {_goster(deger)}{birim} x "
                             f"{tl(p['coefficient_kurus'])} = {tl(int(tutar))}")

    kurus = int(toplam)
    if rule.min_kurus and kurus < rule.min_kurus:
        hesap.adimlar.append(f"Asgari tutar uygulandı: {tl(rule.min_kurus)}")
        kurus, hesap.asgari_uygulandi = rule.min_kurus, True
    adim = rule.rounding_kurus or 0
    if adim > 1 and kurus % adim:
        yuvarlanmis = int((Decimal(kurus) / adim).to_integral_value(rounding=ROUND_CEILING)) * adim
        hesap.adimlar.append(f"Yukarı yuvarlandı: {tl(kurus)} -> {tl(yuvarlanmis)}")
        kurus, hesap.yuvarlandi = yuvarlanmis, True
    if kurus > EN_BUYUK_TUTAR_KURUS:
        raise FiyatHatasi("Hesaplanan tutar çok büyük; lütfen değerleri kontrol edin.")
    hesap.kurus = kurus
    hesap.adimlar.append(f"Tahmini toplam: {tl(kurus)}")
    return hesap


def _goster(sayi):
    """Decimal('2.50') -> '2,5'"""
    metin = format(sayi.normalize(), "f")
    return metin.replace(".", ",")
