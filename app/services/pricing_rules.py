"""Fiyat kurallarının panelden yönetimi (SD-10/B).

Hesap services/pricing.py'dedir (SD-07/A); bu modül yalnızca kuralları ekler,
günceller ve pasife alır. Kaydetmeden önce kural, motorun kendi denetiminden
(pricing.rule_parameters) ve aşağıdaki kurallardan geçer; bozuk kural
veritabanına hiç yazılmaz.

Kural tipine göre (docs/db-schema.md):
- fixed:    yalnızca temel ücret; parametre yok
- per_unit: tek parametre (miktar x katsayı); temel ücret kullanılmaz
- linear:   temel ücret + en az bir parametre
"""
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import RULE_TYPES, PricingRule
from . import pricing
from ._scope import require_id

AD_UZUNLUK = 120
PARAMETRE_AD_UZUNLUK = 40
EN_COK_PARAMETRE = 5
EN_BUYUK_KURUS = 100_000_000  # tek alan için 1 milyon TL


class KuralFormHatasi(ValueError):
    """İşletme sahibine gösterilebilir doğrulama hatası."""


def _tam_sayi(ad, deger):
    if isinstance(deger, bool) or not isinstance(deger, int) or not 0 <= deger <= EN_BUYUK_KURUS:
        raise KuralFormHatasi(f"{ad} 0 ile 1.000.000 TL arasında olmalı.")
    return deger


def temizle(*, name, rule_type, base_kurus=0, parameters=(), min_kurus=0, rounding_kurus=0):
    """Girdiyi denetleyip kaydedilecek alanları döndürür; kural bozuksa KuralFormHatasi."""
    name = (name or "").strip()
    if not name or len(name) > AD_UZUNLUK:
        raise KuralFormHatasi(f"Kural adı 1-{AD_UZUNLUK} karakter olmalı.")
    if rule_type not in RULE_TYPES:
        raise KuralFormHatasi("Geçersiz kural tipi.")

    temiz, gorulen = [], set()
    for p in parameters or ():
        ad = (p.get("name") or "").strip()
        if not ad or len(ad) > PARAMETRE_AD_UZUNLUK:
            raise KuralFormHatasi(f"Parametre adı 1-{PARAMETRE_AD_UZUNLUK} karakter olmalı.")
        anahtar = pricing.normalize(ad)
        if anahtar in gorulen:
            raise KuralFormHatasi(f"Aynı parametre iki kez yazılmış: {ad}")
        gorulen.add(anahtar)
        temiz.append({"name": ad, "unit": (p.get("unit") or "").strip()[:PARAMETRE_AD_UZUNLUK],
                      "coefficient_kurus": _tam_sayi(f"{ad} katsayısı", p.get("coefficient_kurus"))})
    if len(temiz) > EN_COK_PARAMETRE:
        raise KuralFormHatasi(f"En fazla {EN_COK_PARAMETRE} parametre olabilir.")

    if rule_type == "fixed":
        temiz = []
    elif rule_type == "per_unit" and len(temiz) != 1:
        raise KuralFormHatasi("Birim fiyat kuralında tam olarak bir parametre olmalı (ör. adet).")
    elif rule_type == "linear" and not temiz:
        raise KuralFormHatasi("Doğrusal kuralda en az bir parametre olmalı (ör. gram, saat).")

    alanlar = {
        "name": name, "rule_type": rule_type, "parameters": temiz,
        "base_kurus": 0 if rule_type == "per_unit" else _tam_sayi("Temel ücret", base_kurus),
        "min_kurus": _tam_sayi("Asgari tutar", min_kurus),
        "rounding_kurus": _tam_sayi("Yuvarlama", rounding_kurus),
    }
    if rule_type == "fixed" and alanlar["base_kurus"] == 0:
        raise KuralFormHatasi("Sabit fiyat kuralında temel ücret 0 olamaz.")
    try:  # motorun kendi denetimi: buradan geçen kural hesapta da çalışır
        pricing.rule_parameters(PricingRule(**alanlar))
    except pricing.KuralHatasi as hata:
        raise KuralFormHatasi(str(hata)) from hata
    return alanlar


def taslak(**girdi):
    """Kaydetmeden denemek için veritabanına eklenmemiş kural (canlı deneme)."""
    return PricingRule(**temizle(**girdi))


def list_rules(*, business_id):
    """İşletmenin tüm kuralları (pasifler dahil), ada göre."""
    business_id = require_id(business_id, "business_id")
    return (db.session.query(PricingRule).filter(PricingRule.business_id == business_id)
            .order_by(PricingRule.name, PricingRule.id).all())


def get_rule(*, business_id, rule_id):
    """Tek kural; başka işletmeninse None."""
    business_id = require_id(business_id, "business_id")
    rule_id = require_id(rule_id, "rule_id")
    return (db.session.query(PricingRule)
            .filter(PricingRule.business_id == business_id, PricingRule.id == rule_id)
            .one_or_none())


def _kaydet():
    try:
        db.session.commit()
    except IntegrityError as hata:  # UNIQUE(business_id, name)
        db.session.rollback()
        raise KuralFormHatasi("Bu adla bir kural zaten var; başka bir ad seçin.") from hata


def create_rule(*, business_id, **girdi):
    business_id = require_id(business_id, "business_id")
    kural = PricingRule(business_id=business_id, **temizle(**girdi))
    db.session.add(kural)
    _kaydet()
    return kural


def update_rule(*, business_id, rule_id, **girdi):
    """Kuralı günceller; başka işletmeninse hiçbir şey yazmaz, None döner."""
    alanlar = temizle(**girdi)
    kural = get_rule(business_id=business_id, rule_id=rule_id)
    if kural is None:
        return None
    for ad, deger in alanlar.items():
        setattr(kural, ad, deger)
    _kaydet()
    return kural


def set_rule_active(*, business_id, rule_id, active):
    """Kuralı kullanıma açar ya da pasife alır (silinmez); yetkisizse None."""
    kural = get_rule(business_id=business_id, rule_id=rule_id)
    if kural is None:
        return None
    kural.is_active = bool(active)
    db.session.commit()
    return kural
