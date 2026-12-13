"""İşletme paneli: ürün yönetimi (SD-09/A)."""
import pytest
from flask import g

from app.extensions import db
from app.forms.owner_products import kurus_cevir
from app.models import Business, Product
from app.services import products
from app.services.accounts import create_user

SIFRE = "Parola123!"
GECERLI = {"name": "Kartvizit", "description": "350 gr", "price": "12,50", "unit_label": "adet"}


@pytest.fixture
def veri(app):
    def temiz_baslat():  # testte açık kalan bağlam önceki kullanıcıyı taşımasın
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a = create_user("sahip_a", SIFRE, "owner")
    sahip_b = create_user("sahip_b", SIFRE, "owner")
    create_user("yeni_sahip", SIFRE, "owner")
    create_user("musteri", SIFRE, "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    b_urunu = Product(business_id=b.id, name="B'nin kupası", unit_price_kurus=900)
    db.session.add(b_urunu)
    db.session.commit()
    return {"a": a.id, "b": b.id, "b_urunu": b_urunu.id}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _ekle(client, **degisen):
    return client.post("/owner/products/new", data={**GECERLI, **degisen})


def _a_urunleri(veri):
    return products.list_products(business_id=veri["a"], include_inactive=True)


def test_urun_ekle_ve_listele(app, veri):
    client = _giris(app)
    assert _ekle(client).status_code == 302
    [urun] = _a_urunleri(veri)
    assert (urun.name, urun.unit_price_kurus, urun.unit_label, urun.is_active) == (
        "Kartvizit", 1250, "adet", True)
    sayfa = client.get("/owner/products").get_data(as_text=True)
    assert "Kartvizit" in sayfa and "12,50 TL" in sayfa
    assert "B&#39;nin kupası" not in sayfa


def test_urun_duzenle(app, veri):
    client = _giris(app)
    _ekle(client)
    [urun] = _a_urunleri(veri)
    form = client.get(f"/owner/products/{urun.id}/edit").get_data(as_text=True)
    assert 'value="12,50"' in form and 'value="Kartvizit"' in form
    assert client.post(f"/owner/products/{urun.id}/edit",
                       data={**GECERLI, "name": "Yeni ad", "price": "1.250"}).status_code == 302
    db.session.refresh(urun)
    assert (urun.name, urun.unit_price_kurus) == ("Yeni ad", 125000)


def test_pasife_al_ve_yeniden_aktif_et(app, veri):
    client = _giris(app)
    _ekle(client)
    [urun] = _a_urunleri(veri)
    client.post(f"/owner/products/{urun.id}/active", data={"active": "0"})
    assert products.list_products(business_id=veri["a"]) == []  # ajan artık görmez
    assert len(_a_urunleri(veri)) == 1  # silinmedi
    client.post(f"/owner/products/{urun.id}/active", data={"active": "1"})
    assert len(products.list_products(business_id=veri["a"])) == 1


@pytest.mark.parametrize("degisen,mesaj", [
    ({"price": "-5"}, "Fiyat negatif olamaz"),
    ({"price": "abc"}, "Geçerli bir fiyat"),
    ({"price": "1,234"}, "Geçerli bir fiyat"),
    ({"price": "99999999999"}, "çok büyük"),
    ({"price": ""}, "Fiyat gerekli"),
    ({"name": "  "}, "Ürün adı gerekli"),
    ({"unit_label": ""}, "Birim gerekli"),
])
def test_form_dogrulamasi(app, veri, degisen, mesaj):
    cevap = _ekle(_giris(app), **degisen)
    assert cevap.status_code == 200
    assert mesaj in cevap.get_data(as_text=True)
    assert _a_urunleri(veri) == []


@pytest.mark.parametrize("metin,kurus", [
    ("0", 0), ("12", 1200), ("12,5", 1250), ("12.50", 1250), ("1.250", 125000),
    ("1.250,75", 125075), (" 3 ", 300),
])
def test_fiyat_cevirme(metin, kurus):
    assert kurus_cevir(metin) == kurus


@pytest.mark.parametrize("yol,veri_govde", [
    ("edit", {**GECERLI, "name": "ele geçirildi"}), ("active", {"active": "0"}),
])
def test_baska_isletmenin_urunu_404(app, veri, yol, veri_govde):
    client = _giris(app)
    adres = f"/owner/products/{veri['b_urunu']}/{yol}"
    assert client.post(adres, data=veri_govde).status_code == 404
    urun = db.session.get(Product, veri["b_urunu"])
    assert (urun.name, urun.is_active) == ("B'nin kupası", True)


def test_baska_isletmenin_duzenleme_sayfasi_ve_asiri_kimlik_404(app, veri):
    client = _giris(app)
    assert client.get(f"/owner/products/{veri['b_urunu']}/edit").status_code == 404
    assert client.get(f"/owner/products/{2**70}/edit").status_code == 404


def test_musteri_403(app, veri):
    client = _giris(app, "musteri")
    assert client.get("/owner/products").status_code == 403
    assert _ekle(client).status_code == 403


def test_isletmesiz_sahip_isletme_olusturmaya_yonlenir(app, veri):
    client = _giris(app, "yeni_sahip")
    cevap = client.get("/owner/products")
    assert cevap.status_code == 302 and cevap.headers["Location"].endswith("/owner/business/new")
    assert _ekle(client).status_code == 403


def test_girissiz_girise_yonlendirilir(app, veri):
    cevap = app.test_client().get("/owner/products")
    assert cevap.status_code == 302 and "/login" in cevap.headers["Location"]


def test_urun_adi_html_olarak_calismaz(app, veri):
    client = _giris(app)
    _ekle(client, name="<script>alert(1)</script>")
    assert "<script>alert(1)" not in client.get("/owner/products").get_data(as_text=True)
