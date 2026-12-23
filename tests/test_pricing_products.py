"""estimate_price panelde eklenen ürünleri de kullanır (SD-09/A kabulü)."""
from types import SimpleNamespace

import pytest
from flask import g

from app.agent.tools import estimate_price, registry
from app.extensions import db
from app.models import Business, PricingRule, Product
from app.services import pricing
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    # Kullanıcılar önce: create_user commit eder, yarım kurulmuş işletme uyarı üretir.
    sahip_a, sahip_b = (create_user(ad, SIFRE, "owner") for ad in ("sahip_a", "sahip_b"))
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    return {"a": a.id, "b": b.id}


def _urun(veri, ad, kurus=5000, birim="adet", isletme="a", **ek):
    db.session.add(Product(business_id=veri[isletme], name=ad, unit_price_kurus=kurus,
                           unit_label=birim, **ek))
    db.session.commit()


def _kural(veri, ad, parametre="adet", katsayi=75):
    db.session.add(PricingRule(
        business_id=veri["a"], name=ad, rule_type="per_unit",
        parameters=[{"name": parametre, "unit": parametre, "coefficient_kurus": katsayi}]))
    db.session.commit()


def _sor(veri, ad=None, isletme="a", **degerler):
    args = {"values": degerler}
    if ad is not None:
        args["rule"] = ad
    return estimate_price.run(args, business_id=veri[isletme])


def test_urun_fiyati_adetle_hesaplanir(veri):
    _urun(veri, "Kupa")
    sonuc = _sor(veri, "Kupa", adet=3)
    assert sonuc["data"]["estimated_total"] == "150,00 TL"
    assert (sonuc["data"]["rule"], sonuc["data"]["label"]) == ("Kupa", "tahmini fiyat")


def test_arac_aciklamasi_urunleri_sayar(veri):
    _urun(veri, "Seramik Kupa")
    isletme = db.session.get(Business, veri["a"])
    [spec] = [t for t in registry.tool_specs(isletme) if t["name"] == "estimate_price"]
    assert "“Seramik Kupa” (adet)" in spec["description"]


@pytest.mark.parametrize("urun, istenen", [
    ("Tişört baskı", "tişört baskısı"), ("Seramik Kupa", "kupa"), ("Kupa", "KUPA"),
    ("Tişört baskı", "tişört baskıları"), ("Kupa", "kupalar"), ("Kupa", "kupayı"),
    ("Kalem", "kalemi"),
])
def test_urun_adi_ek_almis_ya_da_kisaltilmis_olabilir(veri, urun, istenen):
    _urun(veri, urun)
    assert _sor(veri, istenen, adet=1)["data"]["rule"] == urun


@pytest.mark.parametrize("urun, istenen", [
    ("Kartvizit", "kartvizit kutusu"), ("Kupa Seti", "kupa"), ("Kupa", "tişört"),
    ("Kart", "kartvizit"), ("Kalem", "kalemlik"), ("Kalem", "kalemtıraş"),
])
def test_baska_urunun_fiyati_donmez(veri, urun, istenen):
    _urun(veri, urun)
    sonuc = _sor(veri, istenen, adet=1)
    assert sonuc["data"]["status"] == "choose_rule"
    assert "estimated_total" not in sonuc["data"]


@pytest.mark.parametrize("birim, adet, beklenen", [
    ("500 adet", 500, "450,00 TL"), ("500 adet", 1000, "900,00 TL"),
    ("500 adet", 700, "900,00 TL"), ("1.000 adet", "1.000", "450,00 TL"),
    ("100'lü paket", 250, "1.350,00 TL"),
])
def test_paket_fiyati_paket_sayisiyla_carpilir(veri, birim, adet, beklenen):
    _urun(veri, "Kartvizit", 45000, birim)
    assert _sor(veri, "Kartvizit", adet=adet)["data"]["estimated_total"] == beklenen


def test_paket_hesabi_adimlarda_gorunur(veri):
    _urun(veri, "Kartvizit", 45000, "500 adet")
    adimlar = " | ".join(_sor(veri, "Kartvizit", adet=700)["data"]["steps"])
    assert "2 paket" in adimlar and "500 adet" in adimlar


@pytest.mark.parametrize("birim", ["paket (500 adet)", "500lü", "2,5 kg", "2.5 kg",
                                   "5li paket", "10x15 cm", "2 x 50 adet"])
def test_paket_boyu_belirsizse_fiyat_verilmez(veri, birim):
    _urun(veri, "Kartvizit", 45000, birim)
    assert _sor(veri, "Kartvizit", adet=500)["ok"] is False


@pytest.mark.parametrize("birim", ["m2", "1 m2", "A4 sayfa"])
def test_birim_adindaki_rakam_paket_sayilmaz(veri, birim):
    _urun(veri, "Branda", 18000, birim)
    assert _sor(veri, "Branda", miktar=2)["data"]["estimated_total"] == "360,00 TL"


def test_miktar_yoksa_sorulur(veri):
    _urun(veri, "Kupa")
    sonuc = _sor(veri, "Kupa")
    assert sonuc["data"]["status"] == "missing_parameters"
    assert [e["name"] for e in sonuc["data"]["missing"]] == ["adet"]


def test_baska_birimli_urun(veri):
    _urun(veri, "Branda", 18000, "m²")
    assert _sor(veri, "Branda", miktar=2)["data"]["estimated_total"] == "360,00 TL"
    assert _sor(veri, "Branda", adet=2)["data"]["estimated_total"] == "360,00 TL"
    assert _sor(veri, "Branda", gram=2)["data"]["status"] == "missing_parameters"


@pytest.mark.parametrize("adet, mesaj", [(0, "sıfırdan büyük"), (-1, "negatif olamaz")])
def test_gecersiz_miktar(veri, adet, mesaj):
    _urun(veri, "Kupa")
    sonuc = _sor(veri, "Kupa", adet=adet)
    assert sonuc["ok"] is False and mesaj in sonuc["message"]


def test_pasif_sifir_fiyatli_ve_baska_isletmenin_urunu_kullanilmaz(veri):
    _urun(veri, "Pasif", is_active=False)
    _urun(veri, "Bedava", 0)
    _urun(veri, "B ürünü", isletme="b")
    for ad in ("Pasif", "Bedava", "B ürünü"):
        assert _sor(veri, ad, adet=1)["ok"] is False


def test_ayni_adda_fiyat_kurali_urunden_once_gelir(veri):
    _urun(veri, "Kartvizit", 999)
    _kural(veri, "Kartvizit")
    assert _sor(veri, "Kartvizit", adet=100)["data"]["estimated_total"] == "75,00 TL"


def test_ad_verilmezse_birden_cok_secenek_varsa_sorulur(veri):
    _kural(veri, "Kartvizit")
    _kural(veri, "PLA baskı", "gram", 150)
    _urun(veri, "Kupa")
    assert _sor(veri, adet=100)["data"]["status"] == "choose_rule"
    assert _sor(veri, gram=10)["data"]["rule"] == "PLA baskı"


def test_tek_urunlu_isletmede_ad_gerekmez(veri):
    _urun(veri, "Kupa")
    assert _sor(veri, adet=2)["data"]["estimated_total"] == "100,00 TL"


def test_panelden_eklenen_urun_fiyat_sorusunda_kullanilir(app, veri):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    client = app.test_client()
    assert client.post("/login", data={"username": "sahip_a", "password": SIFRE}).status_code == 302
    assert client.post("/owner/products/new", data={
        "name": "Defter", "price": "12,50", "unit_label": "adet", "description": ""
    }).status_code == 302
    sonuc = registry.execute("estimate_price", {"rule": "Defter", "values": {"adet": 4}},
                             business=db.session.get(Business, veri["a"]), customer_id=1,
                             conversation_id=1)
    assert sonuc["data"]["estimated_total"] == "50,00 TL"


def test_paket_yuvarlamasi_musteri_mesajinda_soylenir(veri):
    _urun(veri, "Kartvizit", 45000, "500 adet")
    assert "500 adetlik 2 paket" in _sor(veri, "Kartvizit", adet=700)["message"]
    assert "500 adetlik 2 paket" in _sor(veri, "Kartvizit", adet=1000)["message"]


# Fiyat kuralı adı: sorgu kural adının bir parçası olabilir ("lux" -> "Kartvizit Lux"),
# ama kural adı sorgunun içinde geçiyor diye başka bir ürüne fiyat verilmez.
@pytest.mark.parametrize("kural, istenen", [
    ("Kart", "kartvizit"), ("Kalem", "kalemlik"), ("Kalem", "kalemtıraş"),
    ("Kartvizit", "kartvizit kutusu"), ("Kartvizit", "kart"), ("PLA baskı", "baskı makinesi"),
])
def test_kural_adi_baska_urune_uymaz(kural, istenen):
    assert pricing.find_rule([SimpleNamespace(name=kural)], istenen) is None


@pytest.mark.parametrize("kural, istenen", [
    ("Kartvizit", "kartvizitler"), ("PLA baskı", "pla baskısı"), ("Kalem", "kalemi"),
    ("İç Sayfa Baskı", "sayfa"), ("Kartvizit Lux", "lux"), ("İç Sayfa Baskı", "iç sayfa"),
])
def test_kural_adi_ekli_ya_da_parcasi_olabilir(kural, istenen):
    assert pricing.find_rule([SimpleNamespace(name=kural)], istenen).name == kural


def test_kart_kurali_varken_kartvizit_fiyati_verilmez(veri):
    _kural(veri, "Kart")
    sonuc = _sor(veri, "kartvizit", adet=500)
    assert sonuc["data"]["status"] == "choose_rule"
    assert "estimated_total" not in sonuc["data"]


# Paketle satılan ürün: müşteri paket sayısı söyleyebilir ("2 paket fotokopi kağıdı").
@pytest.mark.parametrize("degerler, beklenen", [
    ({"paket": 2}, "370,00 TL"), ({"paket": "2"}, "370,00 TL"), ({"paket": 1}, "185,00 TL"),
    ({"yaprak": 1000}, "370,00 TL"), ({"yaprak": 700}, "370,00 TL"),
])
def test_paket_sayisiyla_fiyat(veri, degerler, beklenen):
    _urun(veri, "A4 Fotokopi Kağıdı", 18500, "500 yaprak")
    sonuc = _sor(veri, "A4 Fotokopi Kağıdı", **degerler)
    assert sonuc["data"]["estimated_total"] == beklenen


def test_paket_sayisi_mesajda_dogru(veri):
    _urun(veri, "A4 Fotokopi Kağıdı", 18500, "500 yaprak")
    assert "500 yapraklık 2 paket" in _sor(veri, "A4 Fotokopi Kağıdı", paket=2)["message"]


def test_tekli_urunde_paket_adet_sayilir(veri):
    _urun(veri, "Kupa")
    assert _sor(veri, "Kupa", paket=3)["data"]["estimated_total"] == "150,00 TL"


@pytest.mark.parametrize("paket, mesaj", [(0, "sıfırdan büyük"), (-1, "negatif olamaz"),
                                          (1.5, "tam sayı"), ("iki", "sayı olmalı")])
def test_gecersiz_paket_sayisi(veri, paket, mesaj):
    _urun(veri, "A4 Fotokopi Kağıdı", 18500, "500 yaprak")
    sonuc = _sor(veri, "A4 Fotokopi Kağıdı", paket=paket)
    assert sonuc["ok"] is False and mesaj in sonuc["message"]


def test_arac_aciklamasi_paketi_soyler(veri):
    _urun(veri, "A4 Fotokopi Kağıdı", 18500, "500 yaprak")
    _urun(veri, "Kupa")
    isletme = db.session.get(Business, veri["a"])
    [spec] = [t for t in registry.tool_specs(isletme) if t["name"] == "estimate_price"]
    assert "“A4 Fotokopi Kağıdı” (miktar: yaprak; 500 yapraklık paket, ya da paket)" in spec["description"]
    assert "“Kupa” (adet)" in spec["description"]
    assert '"paket"' in spec["description"]


@pytest.mark.parametrize("ad", ["Siyah beyaz baskı (sayfa)", "“Siyah beyaz baskı”", "“Siyah beyaz baskı” (sayfa)"])
def test_listedeki_yazimla_gonderilen_ad_eslesir(veri, ad):
    """Değerlendirme FYT-07: model adı araç listesindeki parantezle birlikte gönderiyordu."""
    _kural(veri, "Siyah beyaz baskı", parametre="sayfa", katsayi=100)
    _kural(veri, "Renkli baskı", parametre="sayfa", katsayi=500)
    assert _sor(veri, ad, sayfa=350)["data"]["estimated_total"] == "350,00 TL"


def test_parantezi_adinda_olan_urun_once_gelir(veri):
    _urun(veri, "Defter", 1000)
    _urun(veri, "Defter (A5)", 2000)
    assert _sor(veri, "Defter (A5)", adet=1)["data"]["estimated_total"] == "20,00 TL"
    assert _sor(veri, "Kalem (adet)", adet=1)["data"]["status"] == "choose_rule"


def test_parantezde_baska_cesit_yaziyorsa_fiyat_donmez(veri):
    _urun(veri, "Defter", 1000)
    _urun(veri, "Kalem", 500)
    assert _sor(veri, "Defter (A3)", adet=1)["data"]["status"] == "choose_rule"
