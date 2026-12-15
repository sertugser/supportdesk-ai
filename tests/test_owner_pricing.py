"""İşletme paneli: fiyat kuralı ayar ekranı (SD-10/B)."""
import pytest
from flask import g

from app.agent.tools import estimate_price
from app.extensions import db
from app.models import Business, PricingRule
from app.services import pricing_rules
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    yeni, diger = create_user("yeni_sahip", SIFRE, "owner"), create_user("diger_sahip", SIFRE, "owner")
    create_user("musteri", SIFRE, "customer")
    a = Business(owner=yeni, name="Yeni Atölye", slug="yeni-atolye")
    b = Business(owner=diger, name="Diğer", slug="diger")
    db.session.add_all([a, b])
    db.session.commit()
    b_kurali = pricing_rules.create_rule(business_id=b.id, name="B kuralı", rule_type="fixed",
                                         base_kurus=999)
    return {"a": a.id, "b": b.id, "b_kurali": b_kurali.id}


def _giris(app, ad="yeni_sahip"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _form(ad, tip, temel="", asgari="", yuvarla="0", parametreler=(), dugme="submit"):
    veri = {"name": ad, "rule_type": tip, "base": temel, "minimum": asgari, "rounding": yuvarla,
            dugme: "1"}
    for i, (p_ad, birim, katsayi, *deneme) in enumerate(parametreler):
        veri.update({f"parameters-{i}-name": p_ad, f"parameters-{i}-unit": birim,
                     f"parameters-{i}-coefficient": katsayi,
                     f"parameters-{i}-deneme": deneme[0] if deneme else ""})
    return veri


PLA = _form("PLA baskı", "linear", "50", "100", "100",
            [("gram", "g", "1,50", "120"), ("saat", "saat", "25", "3")])


def _fiyat(isletme_id, kural, **degerler):
    sonuc = estimate_price.run({"rule": kural, "values": degerler}, business_id=isletme_id)
    return (sonuc["data"] or {}).get("estimated_total")


def _kural_sayisi(isletme_id):
    return db.session.query(PricingRule).filter_by(business_id=isletme_id).count()


def test_yeni_isletme_sifirdan_kural_kurup_fiyat_alir(app, veri):
    """SD-10/B kabulü: kural yokken fiyat yok; panelden kurulunca asistanın aracı hesaplar."""
    assert _fiyat(veri["a"], "PLA baskı", gram=120, saat=3) is None
    cevap = _giris(app).post("/owner/pricing/new", data=PLA)
    assert cevap.status_code == 302
    assert _fiyat(veri["a"], "PLA baskı", gram=120, saat=3) == "305,00 TL"


def test_birim_fiyat_kurali(app, veri):
    _giris(app).post("/owner/pricing/new", data=_form(
        "Kartvizit", "per_unit", asgari="50", parametreler=[("adet", "adet", "0,75")]))
    assert _fiyat(veri["a"], "Kartvizit", adet=500) == "375,00 TL"
    assert _fiyat(veri["a"], "Kartvizit", adet=10) == "50,00 TL"  # asgari tutar


def test_sabit_fiyat_kurali(app, veri):
    _giris(app).post("/owner/pricing/new", data=_form("Logo tasarımı", "fixed", "1.500"))
    assert _fiyat(veri["a"], "Logo tasarımı") == "1.500,00 TL"


def test_kaydetmeden_hesapla(app, veri):
    cevap = _giris(app).post("/owner/pricing/new", data={**PLA, "submit": "", "hesapla": "1"})
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 200
    assert "305,00 TL" in html and "Temel ücret: 50,00 TL" in html
    assert _kural_sayisi(veri["a"]) == 0  # kaydedilmedi


def test_hesaplada_eksik_deger_gosterilir(app, veri):
    data = _form("PLA baskı", "linear", "50", parametreler=[("gram", "g", "1,50", "120"),
                                                            ("saat", "saat", "25")], dugme="hesapla")
    html = _giris(app).post("/owner/pricing/new", data=data).get_data(as_text=True)
    assert "Eksik değer: saat" in html


@pytest.mark.parametrize("data,mesaj", [
    (_form("Boş doğrusal", "linear", "10"), "en az bir parametre"),
    (_form("İki birim", "per_unit", parametreler=[("adet", "", "1"), ("sayfa", "", "2")]),
     "tam olarak bir parametre"),
    (_form("Tekrar", "linear", parametreler=[("gram", "", "1"), ("Gram", "", "2")]),
     "iki kez"),
    (_form("Sıfır sabit", "fixed", "0"), "temel ücret 0 olamaz"),
])
def test_hatali_kural_kaydedilmez(app, veri, data, mesaj):
    cevap = _giris(app).post("/owner/pricing/new", data=data)
    assert cevap.status_code == 200
    assert mesaj in cevap.get_data(as_text=True)
    assert _kural_sayisi(veri["a"]) == 0


def test_negatif_katsayi_reddedilir(app, veri):
    data = _form("Eksi", "per_unit", parametreler=[("adet", "", "-1")])
    html = _giris(app).post("/owner/pricing/new", data=data).get_data(as_text=True)
    assert "negatif" in html and _kural_sayisi(veri["a"]) == 0


def test_ayni_adla_ikinci_kural_reddedilir(app, veri):
    client = _giris(app)
    client.post("/owner/pricing/new", data=PLA)
    html = client.post("/owner/pricing/new", data=PLA).get_data(as_text=True)
    assert "Bu adla bir kural zaten var" in html
    assert _kural_sayisi(veri["a"]) == 1


def test_duzenle_ve_yeni_katsayiyla_hesap(app, veri):
    client = _giris(app)
    client.post("/owner/pricing/new", data=PLA)
    kural = db.session.query(PricingRule).filter_by(business_id=veri["a"]).one()
    form = client.get(f"/owner/pricing/{kural.id}/edit").get_data(as_text=True)
    assert 'value="PLA baskı"' in form and 'value="1,50"' in form and 'value="gram"' in form
    yeni = _form("PLA baskı", "linear", "50", "100", "100",
                 [("gram", "g", "2", ""), ("saat", "saat", "25", "")])
    assert client.post(f"/owner/pricing/{kural.id}/edit", data=yeni).status_code == 302
    assert _fiyat(veri["a"], "PLA baskı", gram=120, saat=3) == "365,00 TL"


def test_pasife_alinan_kural_kullanilmaz(app, veri):
    client = _giris(app)
    client.post("/owner/pricing/new", data=PLA)
    kural_id = db.session.query(PricingRule.id).filter_by(business_id=veri["a"]).scalar()
    client.post(f"/owner/pricing/{kural_id}/active", data={"active": "0"})
    assert _fiyat(veri["a"], "PLA baskı", gram=120, saat=3) is None
    html = client.get("/owner/pricing").get_data(as_text=True)
    assert "Pasif" in html and "PLA baskı" in html


@pytest.mark.parametrize("islem", ["edit_get", "edit_post", "active"])
def test_baska_isletmenin_kurali_404(app, veri, islem):
    client = _giris(app)
    adres = f"/owner/pricing/{veri['b_kurali']}"
    cevap = {"edit_get": lambda: client.get(adres + "/edit"),
             "edit_post": lambda: client.post(adres + "/edit", data=_form("Ele geçti", "fixed", "1")),
             "active": lambda: client.post(adres + "/active", data={"active": "0"})}[islem]()
    assert cevap.status_code == 404
    kural = db.session.get(PricingRule, veri["b_kurali"])
    assert (kural.name, kural.is_active) == ("B kuralı", True)


def test_liste_yalnizca_kendi_kurallari(app, veri):
    html = _giris(app).get("/owner/pricing").get_data(as_text=True)
    assert "B kuralı" not in html and "Henüz fiyat kuralı yok" in html


def test_musteri_403(app, veri):
    assert _giris(app, "musteri").get("/owner/pricing").status_code == 403


def test_seed_kurali_formda_dolu_acilir(app, veri):
    """Seed'deki gibi yuvarlamalı doğrusal kural düzenleme formunda kaybolmadan açılır."""
    kural = pricing_rules.create_rule(business_id=veri["a"], name="ABS baskı", rule_type="linear",
                                      base_kurus=5000, min_kurus=12000, rounding_kurus=100,
                                      parameters=[{"name": "gram", "unit": "g", "coefficient_kurus": 220}])
    html = _giris(app).get(f"/owner/pricing/{kural.id}/edit").get_data(as_text=True)
    assert 'value="2,20"' in html and 'value="120,00"' in html
    assert '<option selected value="100">' in html or 'value="100" selected' in html
