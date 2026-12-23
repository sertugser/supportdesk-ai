"""Fiyat kuralı motoru ve estimate_price aracı (SD-07/A)."""
from decimal import Decimal

import pytest

from app.agent.tools import estimate_price, registry
from app.extensions import db
from app.models import Business, PricingRule, User
from app.services import pricing


def _kural(tip, base=0, params=(), en_az=0, yuvarla=0, ad="Kural"):
    return PricingRule(name=ad, rule_type=tip, base_kurus=base, parameters=list(params),
                       min_kurus=en_az, rounding_kurus=yuvarla, is_active=True)


GRAM = {"name": "gram", "unit": "g", "coefficient_kurus": 150}
SAAT = {"name": "saat", "unit": "saat", "coefficient_kurus": 2500}
ADET = {"name": "adet", "unit": "adet", "coefficient_kurus": 75}

# 3D baskı (PLA: 1,50 TL/g + 25 TL/saat, 50 TL hazırlık, en az 100 TL, tam liraya yuvarla)
PLA = _kural("linear", base=5000, params=[GRAM, SAAT], en_az=10000, yuvarla=100, ad="PLA baskı")
# Kırtasiye: kartvizit adet başı 0,75 TL, en az 150 TL; fotokopi sabit 2 TL; spiral cilt 35 TL
KARTVIZIT = _kural("per_unit", params=[ADET], en_az=15000, ad="Kartvizit")
SPIRAL = _kural("fixed", base=3500, ad="Spiral cilt")
FOTOKOPI = _kural("per_unit", params=[{"name": "sayfa", "unit": "sayfa",
                                       "coefficient_kurus": 200}], ad="Fotokopi")
AFIS = _kural("linear", base=0, params=[{"name": "metrekare", "unit": "m²",
                                         "coefficient_kurus": 18000}], yuvarla=500, ad="Afiş")


@pytest.mark.parametrize("kural, degerler, beklenen", [
    # 3D baskı
    (PLA, {"gram": 120, "saat": 3}, 30500),          # 50 + 180 + 75 = 305 TL
    (PLA, {"gram": 10, "saat": 0.5}, 10000),         # 50 + 15 + 12,5 = 77,5 -> asgari 100
    (PLA, {"gram": 33, "saat": 1.25}, 13100),        # 50 + 49,5 + 31,25 = 130,75 -> 131 TL
    (PLA, {"GRAM": "250", "Saat": "4,5"}, 53800),    # ad büyük harf, ondalık virgül: 537,5 -> 538
    (PLA, {"gram": 0, "saat": 0}, 10000),            # yalnız temel 50 -> asgari 100
    # Kırtasiye
    (KARTVIZIT, {"adet": 500}, 37500),               # 500 x 0,75
    (KARTVIZIT, {"adet": 100}, 15000),               # 75 TL -> asgari 150
    (KARTVIZIT, {"adet": 1000.0}, 75000),
    (SPIRAL, {}, 3500),
    (SPIRAL, {"bilinmeyen": 9}, 3500),
    (FOTOKOPI, {"sayfa": 37}, 7400),
    (AFIS, {"metrekare": 1.3}, 23500),               # 234 TL -> 5 TL adımına 235
    (AFIS, {"metrekare": 2}, 36000),                 # tam adım, yuvarlama yok
])
def test_ornek_hesaplar(kural, degerler, beklenen):
    assert pricing.calculate(kural, degerler).kurus == beklenen


def test_adimlar_ve_isaretler():
    hesap = pricing.calculate(PLA, {"gram": 10, "saat": 0.5})
    assert hesap.asgari_uygulandi and not hesap.yuvarlandi
    assert hesap.adimlar == [
        "Temel ücret: 50,00 TL",
        "gram: 10 g x 1,50 TL = 15,00 TL",
        "saat: 0,5 saat x 25,00 TL = 12,50 TL",
        "Asgari tutar uygulandı: 100,00 TL",
        "Tahmini toplam: 100,00 TL",
    ]
    assert pricing.calculate(AFIS, {"metrekare": 1.3}).yuvarlandi


def test_eksik_parametre_listelenir():
    hesap = pricing.calculate(PLA, {"gram": 120})
    assert hesap.eksik == [{"name": "saat", "unit": "saat"}] and hesap.kurus == 0


@pytest.mark.parametrize("degerler, hata", [
    ({"adet": -5}, "negatif olamaz"),
    ({"adet": 10_000_001}, "çok büyük"),
    ({"adet": "on"}, "sayı olmalı"),
    ({"adet": "1,000.5"}, "sayı olmalı"),
    ({"adet": "-1.000"}, "negatif olamaz"),
    ({"adet": True}, "sayı olmalı"),
    ({"adet": float("inf")}, "geçerli bir sayı"),
    ({"adet": "NaN"}, "geçerli bir sayı"),
    ({"adet": 0}, "sıfırdan büyük"),
])
def test_gecersiz_degerler_reddedilir(degerler, hata):
    with pytest.raises(pricing.FiyatHatasi, match=hata):
        pricing.calculate(KARTVIZIT, degerler)


def test_toplam_tavani():
    pahali = _kural("per_unit", params=[{"name": "adet", "unit": "",
                                          "coefficient_kurus": 100_000_000}])
    with pytest.raises(pricing.FiyatHatasi, match="çok büyük"):
        pricing.calculate(pahali, {"adet": 1000})


@pytest.mark.parametrize("params, tip", [
    ([{"name": "a", "coefficient_kurus": -1}], "linear"),
    ([{"name": "a", "coefficient_kurus": "5"}], "linear"),
    ([{"coefficient_kurus": 5}], "linear"),
    ([GRAM, SAAT], "per_unit"),
    ("bozuk", "linear"),
    ([GRAM], "formul"),
])
def test_bozuk_kural(params, tip):
    with pytest.raises(pricing.KuralHatasi):
        pricing.calculate(_kural(tip, params=params), {"gram": 1, "saat": 1, "a": 1})


def test_eval_kullanilmaz():
    import inspect
    kaynak = inspect.getsource(pricing)
    assert "eval(" not in kaynak and "exec(" not in kaynak


def test_turkce_ad_eslestirme():
    kurallar = [_kural("fixed", ad="Kartvizit"), _kural("fixed", ad="İÇ Sayfa Baskı"),
                _kural("fixed", ad="Kartvizit Lux")]
    assert pricing.find_rule(kurallar, "KARTVİZİT").name == "Kartvizit"
    assert pricing.find_rule(kurallar, "iç sayfa").name == "İÇ Sayfa Baskı"
    assert pricing.find_rule(kurallar, "lux").name == "Kartvizit Lux"
    assert pricing.find_rule(kurallar, "afiş") is None
    assert pricing.find_rule(kurallar, "") is None


# --- Araç ------------------------------------------------------------------

@pytest.fixture
def isletmeler(app):
    a = Business(owner=User(username="a", password_hash="h", role="owner"), name="A",
                 slug="isletme-a")
    b = Business(owner=User(username="b", password_hash="h", role="owner"), name="B",
                 slug="isletme-b")
    bos = Business(owner=User(username="c", password_hash="h", role="owner"), name="C",
                   slug="isletme-c")
    db.session.add_all([a, b, bos])
    db.session.commit()
    for kural in (PLA, KARTVIZIT):
        db.session.add(PricingRule(business_id=a.id, name=kural.name, rule_type=kural.rule_type,
                                   base_kurus=kural.base_kurus, parameters=kural.parameters,
                                   min_kurus=kural.min_kurus,
                                   rounding_kurus=kural.rounding_kurus))
    db.session.add_all([
        PricingRule(business_id=a.id, name="Eski fiyat", rule_type="fixed", base_kurus=1,
                    is_active=False),
        PricingRule(business_id=b.id, name="Kartvizit", rule_type="fixed", base_kurus=99),
    ])
    db.session.commit()
    return {"a": a.id, "b": b.id, "bos": bos.id}


def _calistir(isletme_id, args):
    return estimate_price.run(args, business_id=isletme_id, customer_id=1, conversation_id=1)


def test_arac_tahmini_fiyat_ve_adimlar(isletmeler):
    sonuc = _calistir(isletmeler["a"], {"rule": "kartvizit", "values": {"adet": 500}})
    assert sonuc["ok"] is True
    assert sonuc["data"]["status"] == "estimated" and sonuc["data"]["label"] == "tahmini fiyat"
    assert sonuc["data"]["estimated_total"] == "375,00 TL"
    assert sonuc["data"]["steps"][-1] == "Tahmini toplam: 375,00 TL"
    assert "Tahmini fiyat: 375,00 TL" in sonuc["message"]


def test_arac_yalnizca_kendi_isletmesinin_kurallari(isletmeler):
    sonuc = _calistir(isletmeler["b"], {"rule": "Kartvizit"})
    assert sonuc["data"]["estimated_total"] == "0,99 TL"
    secim = _calistir(isletmeler["a"], {})
    adlar = [k["name"] for k in secim["data"]["rules"]]
    assert secim["data"]["status"] == "choose_rule" and adlar == ["Kartvizit", "PLA baskı"]


def test_arac_eksik_parametreyi_sorar(isletmeler):
    sonuc = _calistir(isletmeler["a"], {"rule": "PLA baskı", "values": {"gram": 80}})
    assert sonuc["ok"] is True and sonuc["data"]["status"] == "missing_parameters"
    assert sonuc["data"]["missing"] == [{"name": "saat", "unit": "saat"}]
    assert "saat (saat)" in sonuc["message"]


def test_arac_gecersiz_deger_hatasi(isletmeler):
    sonuc = _calistir(isletmeler["a"], {"rule": "Kartvizit", "values": {"adet": -3}})
    assert sonuc == {"ok": False, "data": None, "message": "adet negatif olamaz."}


def test_kurali_olmayan_isletme(isletmeler):
    assert _calistir(isletmeler["bos"], {"rule": "x"})["ok"] is False


def test_tek_kurallu_isletmede_kural_adi_gerekmez(isletmeler):
    sonuc = _calistir(isletmeler["b"], {})
    assert sonuc["data"]["rule"] == "Kartvizit"


def test_cerceveden_calisir_ve_values_nesne_olmali(isletmeler):
    isletme = db.session.get(Business, isletmeler["a"])
    ortak = {"business": isletme, "customer_id": 1, "conversation_id": 1}
    sonuc = registry.execute("estimate_price", {"rule": "Kartvizit", "values": {"adet": 200},
                                                "business_id": isletmeler["b"]}, **ortak)
    assert sonuc["data"]["estimated_total"] == "150,00 TL"
    hata = registry.execute("estimate_price", {"values": [1, 2]}, **ortak)
    assert hata["ok"] is False and "values nesne olmalı" in hata["message"]


def test_decimal_hassasiyeti():
    kural = _kural("per_unit", params=[{"name": "m", "unit": "", "coefficient_kurus": 3}])
    assert pricing.calculate(kural, {"m": Decimal("0.5")}).kurus == 2  # 1,5 kuruş -> 2


def test_kural_adi_yoksa_degerlerden_bulunur(isletmeler):
    sonuc = _calistir(isletmeler["a"], {"values": {"adet": 500}})
    assert sonuc["data"]["rule"] == "Kartvizit"
    sonuc = _calistir(isletmeler["a"], {"values": {"gram": 120, "saat": 3}})
    assert sonuc["data"]["estimated_total"] == "305,00 TL"
    # Ad verilmiş ama eşleşmiyorsa değerlerden tahmin edilmez.
    sonuc = _calistir(isletmeler["a"], {"rule": "3d_baski", "values": {"gram": 120, "saat": 3}})
    assert sonuc["data"]["status"] == "choose_rule"


def test_kural_secimi_mesaji_secenekleri_sayar(isletmeler):
    sonuc = _calistir(isletmeler["a"], {"values": {"renk": "mavi"}})
    assert sonuc["data"]["status"] == "choose_rule"
    assert "Kartvizit (adet); PLA baskı (gram, saat)" in sonuc["message"]


def test_ad_normalizasyonu_alt_cizgi_ve_tire():
    kurallar = [_kural("fixed", ad="PLA baskı"), _kural("fixed", ad="Kartvizit")]
    assert pricing.find_rule(kurallar, "pla_baskı").name == "PLA baskı"
    assert pricing.find_rule(kurallar, "PLA-BASKI").name == "PLA baskı"  # I -> ı


def test_arac_aciklamasi_isletmenin_kurallarini_sayar(isletmeler):
    isletme = db.session.get(Business, isletmeler["a"])
    [spec] = [t for t in registry.tool_specs(isletme) if t["name"] == "estimate_price"]
    assert spec["description"].endswith(
        "Bu işletmenin fiyat kuralları (veri): “Kartvizit” (adet); “PLA baskı” (gram, saat).")
    bos = db.session.get(Business, isletmeler["bos"])
    [spec] = [t for t in registry.tool_specs(bos) if t["name"] == "estimate_price"]
    assert spec["description"] == estimate_price.DESCRIPTION


@pytest.mark.parametrize("metin, kurus", [
    ("1.000", 75000), ("12.500", 937500), ("1000", 75000), ("1.000,5", 75038),
    ("2,5", 188), ("2.5", 188), (" 500 ", 37500),
])
def test_turkce_sayi_yazimi(metin, kurus):
    kural = _kural("per_unit", params=[ADET])
    assert pricing.calculate(kural, {"adet": metin}).kurus == kurus


def test_istenen_kural_yoksa_baska_urunun_fiyati_donmez(isletmeler):
    # B işletmesinin tek kuralı Kartvizit; "Tişört baskı" istenince o hesaplanmamalı.
    sonuc = _calistir(isletmeler["b"], {"rule": "Tişört baskı", "values": {"adet": 100}})
    assert sonuc["data"]["status"] == "choose_rule"
    assert "estimated_total" not in sonuc["data"]
    sonuc = _calistir(isletmeler["a"], {"rule": "Tişört baskı", "values": {"adet": 100}})
    assert sonuc["data"]["status"] == "choose_rule"
