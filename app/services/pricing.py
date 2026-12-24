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
from . import products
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
    paket_notu: str = ""  # paketle satışta müşteriye söylenecek: "500 adetlik 2 paket"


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


# "500 adet", "1.000 adet", "100'lü paket": baştaki sayı paket boyudur.
_PAKET = re.compile(r"\s*(\d{1,3}(?:\.\d{3})+|\d+)(?=\s|$|['’])\s*(.*)")
# Boy olarak okunamayan sayı ("paket (500 adet)", "500lü", "2,5 kg"): belirsiz.
# "m2", "A4" gibi birim adının parçası olan rakam sayılmaz.
_BELIRSIZ_BOY = re.compile(r"(?<![^\W\d_])(?<!\d)\d")
# Ürün adına gelebilecek çekim ekleri: çoğul, iyelik ve belirtme.
_CEKIM_EKI = re.compile(r"(lar|ler)?([sy]?[ıiuü])?")


@dataclass
class UrunKurali:
    """Paneldeki ürün, birim fiyat x miktar kuralı gibi hesaplanır (SD-09/A)."""

    name: str
    parameters: list
    paket: int = 1  # fiyat kaç birim için geçerli
    rule_type: str = "per_unit"
    base_kurus: int = 0
    min_kurus: int = 0
    rounding_kurus: int = 0
    product_id: int | None = None


def _urun_kurali(urun):
    """Üründen kural; fiyatı yoksa ya da paket boyu anlaşılmıyorsa None."""
    if urun.unit_price_kurus <= 0:
        return None
    etiket = (urun.unit_label or "").strip()
    paket, birim = 1, etiket or "adet"
    eslesme = _PAKET.match(etiket)
    if eslesme:
        paket = int(eslesme.group(1).replace(".", ""))
        kalan = eslesme.group(2)
        birim = kalan if kalan and kalan[0].isalpha() else "adet"
    else:
        kalan = etiket
    if _BELIRSIZ_BOY.search(kalan) or paket < 1:
        return None
    ad = "adet" if normalize(birim) == "adet" else "miktar"
    return UrunKurali(urun.name, [{"name": ad, "unit": birim,
                                   "coefficient_kurus": urun.unit_price_kurus}], paket,
                      product_id=urun.id)


def list_product_rules(*, business_id):
    """İşletmenin satıştaki, otomatik fiyatlanabilen ürünleri."""
    kurallar = (_urun_kurali(u) for u in products.list_products(business_id=business_id))
    return [k for k in kurallar if k is not None]


def find_product(urun_kurallari, ad):
    """Ada göre ürün. Başka bir ürünün fiyatı dönmesin diye kural aramasından sıkıdır:
    tam ad; çekim eki almış ad ("tişört baskısı", "kupalar"); ya da adın son
    sözcükleri ("kupa" -> "Seramik Kupa"). "Kartvizit kutusu" Kartvizit'e,
    "kalemlik" Kalem'e uymaz."""
    aranan = normalize(ad)
    if not aranan:
        return None
    for uyar in (
        lambda u: u == aranan,
        lambda u: aranan.startswith(u) and bool(_CEKIM_EKI.fullmatch(aranan[len(u):])),
        lambda u: u.endswith(" " + aranan),
    ):
        bulunan = [k for k in urun_kurallari if uyar(normalize(k.name))]
        if bulunan:
            return bulunan[0] if len(bulunan) == 1 else None
    return None


def ile_lik(kelime):
    """"yaprak" -> "yapraklık", "adet" -> "adetlik": son ünlüye göre -lık/-lik/-luk/-lük."""
    for harf in reversed(normalize(kelime)):
        for unluler, ek in (("aı", "lık"), ("ei", "lik"), ("ou", "luk"), ("öü", "lük")):
            if harf in unluler:
                return kelime + ek
    return kelime + "lik"


def product_values(kural, degerler):
    """Model "adet", "miktar", birim adı ya da "paket" yazabilir; kuralın parametresine çevrilir.

    "paket" paket sayısıdır: "500 yaprak" birimli üründe {"paket": 2} 1000 yapraktır.
    """
    if not isinstance(degerler, dict):
        return {}
    param = kural.parameters[0]
    kabul = {"adet", "miktar", normalize(param["unit"])}
    anahtarlar = {normalize(str(a)): d for a, d in degerler.items()}
    for anahtar, deger in anahtarlar.items():
        if anahtar in kabul:
            return {param["name"]: deger}
    if "paket" in anahtarlar:
        sayi = _sayi("paket", anahtarlar["paket"])
        if sayi == 0:
            raise FiyatHatasi("paket sayısı sıfırdan büyük olmalı.")
        if sayi != sayi.to_integral_value():
            raise FiyatHatasi("paket sayısı tam sayı olmalı.")
        return {param["name"]: sayi * kural.paket}
    return {}


def find_rule(rules, ad):
    """Ada göre kural; yoksa ya da birden çok kural uyuyorsa None.

    Sırayla: tam ad; çekim eki almış ad ("kartvizitler"); ya da adın tam
    sözcüklerinden bir parça ("lux" -> "Kartvizit Lux"). Kural adı sorgunun
    içinde geçiyor diye eşleşmez: "kartvizit" Kart'a, "kartvizit kutusu"
    Kartvizit'e uymaz.
    """
    aranan = normalize(ad)
    if not aranan:
        return None
    for uyar in (
        lambda k: k == aranan,
        lambda k: aranan.startswith(k) and bool(_CEKIM_EKI.fullmatch(aranan[len(k):])),
        lambda k: f" {aranan} " in f" {k} ",
    ):
        bulunan = [r for r in rules if uyar(normalize(r.name))]
        if bulunan:
            return bulunan[0] if len(bulunan) == 1 else None
    return None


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
    paket = getattr(rule, "paket", 1)
    for p in params:
        deger = _sayi(p["name"], eslesen[p["name"]])
        if rule.rule_type == "per_unit" and deger == 0:
            raise FiyatHatasi(f"{p['name']} sıfırdan büyük olmalı.")
        birim = f" {p['unit']}" if p["unit"] else ""
        miktar = f"{_goster(deger)}{birim}"
        if paket > 1:  # paketle satılan ürün: yarım paket olmaz, yukarı yuvarlanır
            deger = (deger / paket).to_integral_value(rounding=ROUND_CEILING)
            miktar += f" = {_goster(deger)} paket ({paket}{birim})"
            hesap.paket_notu = f"{paket} {ile_lik(p['unit'] or 'adet')} {_goster(deger)} paket"
        tutar = (deger * p["coefficient_kurus"]).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        toplam += tutar
        hesap.adimlar.append(f"{p['name']}: {miktar} x "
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


def order_summary(rule, degerler):
    """Sipariş için "Tişört baskı, 3 adet". Sipariş fiyat sorusundan sıkıdır: miktar sıfır
    ya da kesirli adet olamaz (FiyatHatasi)."""
    params = rule_parameters(rule)
    eslesen = _degerleri_eslestir(params, degerler)
    parcalar = [rule.name]
    for p in params:
        sayi, birim = _sayi(p["name"], eslesen[p["name"]]), p["unit"] or p["name"]
        if sayi == 0:
            raise FiyatHatasi(f"{p['name']} sıfırdan büyük olmalı.")
        if "adet" in (normalize(p["name"]), normalize(birim)) and sayi != sayi.to_integral_value():
            raise FiyatHatasi("adet tam sayı olmalı.")
        parcalar.append(f"{_goster(sayi)} {birim}")
    return ", ".join(parcalar)


def _goster(sayi):
    """Decimal('2.50') -> '2,5'"""
    metin = format(sayi.normalize(), "f")
    return metin.replace(".", ",")
