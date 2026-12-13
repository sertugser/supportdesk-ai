"""Roller ve erişim kontrolü (SD-02/B)."""
import pytest
from flask import g

from app.extensions import db
from app.models import Business, Order, Product
from app.roles import role_required
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():  # testte açık kalan bağlam önceki kullanıcıyı taşımasın
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)

    @app.get("/_test/sahip")
    @role_required("owner")
    def yalniz_sahip():
        return "sahip sayfası"

    @app.get("/_test/musteri")
    @role_required("customer")
    def yalniz_musteri():
        return "müşteri sayfası"

    sahip_a = create_user("sahip_a", SIFRE, "owner")
    sahip_b = create_user("sahip_b", SIFRE, "owner")
    musteri = create_user("musteri", SIFRE, "customer")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([Business(owner=sahip_a, name="A", slug="isletme-a"), b])
    db.session.commit()
    urun = Product(business_id=b.id, name="B ürünü", unit_price_kurus=100)
    siparis = Order(business_id=b.id, customer_id=musteri.id, reference_code="B-0001")
    db.session.add_all([urun, siparis])
    db.session.commit()
    return {"b_urunu": urun.id, "b_siparisi": siparis.id}


def _giris(app, ad):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def test_bilinmeyen_rol_hata():
    with pytest.raises(ValueError):
        role_required("admin")


@pytest.mark.parametrize("adres", ["/_test/sahip", "/_test/musteri", "/owner/products",
                                   "/owner/orders"])
def test_girissiz_kullanici_girise_yonlenir(app, veri, adres):
    cevap = app.test_client().get(adres)
    assert cevap.status_code == 302
    assert "/login?next=" in cevap.headers["Location"]


def test_dekorator_rolu_ayirir(app, veri):
    sahip, musteri = _giris(app, "sahip_a"), _giris(app, "musteri")
    assert sahip.get("/_test/sahip").status_code == 200
    assert sahip.get("/_test/musteri").status_code == 403
    assert musteri.get("/_test/musteri").status_code == 200
    assert musteri.get("/_test/sahip").status_code == 403


@pytest.mark.parametrize("adres", ["/owner/products", "/owner/products/new", "/owner/orders",
                                   "/owner/orders/new"])
def test_musteri_paneli_acamaz(app, veri, adres):
    cevap = _giris(app, "musteri").get(adres)
    assert cevap.status_code == 403
    assert "erişim yetkiniz yok" in cevap.get_data(as_text=True)


def test_sahip_baska_isletmenin_kaydini_acamaz(app, veri):
    client = _giris(app, "sahip_a")
    assert client.get(f"/owner/products/{veri['b_urunu']}/edit").status_code == 404
    assert client.get(f"/owner/orders/{veri['b_siparisi']}").status_code == 404
