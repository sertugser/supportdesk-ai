"""CSRF, çerez bayrakları ve iframe koruması (SD-02/C)."""
import re

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.security import gomulebilir_mi
from app.services.accounts import create_user

SIFRE = "Parola123!"


class CsrfAcik(TestConfig):
    WTF_CSRF_ENABLED = True


@pytest.fixture
def csrf_app():
    app = create_app(CsrfAcik)
    with app.app_context():
        db.create_all()
        create_user("musteri", SIFRE, "customer")
        yield app
        db.session.remove()
        db.drop_all()


def _meta_belirteci(sayfa):
    return sayfa.split('<meta name="csrf-token" content="')[1].split('"')[0]


def test_belirtecsiz_post_400(csrf_app):
    client = csrf_app.test_client()
    for adres in ("/login", "/register", "/logout"):
        assert client.post(adres, data={"username": "musteri", "password": SIFRE}).status_code == 400


def test_form_belirteciyle_giris(csrf_app):
    client = csrf_app.test_client()
    sayfa = client.get("/login").get_data(as_text=True)
    belirtec = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', sayfa).group(1)
    cevap = client.post("/login", data={"username": "musteri", "password": SIFRE,
                                        "csrf_token": belirtec})
    assert cevap.status_code == 302


def test_meta_belirteci_fetch_basligiyla_kabul(csrf_app):
    client = csrf_app.test_client()
    belirtec = _meta_belirteci(client.get("/login").get_data(as_text=True))
    cevap = client.post("/login", data={"username": "musteri", "password": SIFRE},
                        headers={"X-CSRFToken": belirtec})
    assert cevap.status_code == 302
    # Giriş sonrası her sayfada meta etiketi var; çıkış başlıkla yapılabiliyor.
    belirtec = _meta_belirteci(client.get("/me").get_data(as_text=True))
    assert client.post("/logout", headers={"X-CSRFToken": belirtec}).status_code == 302


def test_oturum_cerezi_bayraklari(app, client):
    create_user("musteri", SIFRE, "customer")
    cevap = client.post("/login", data={"username": "musteri", "password": SIFRE})
    cerez = next(c for c in cevap.headers.getlist("Set-Cookie") if c.startswith("session="))
    assert "HttpOnly" in cerez
    assert "SameSite=Lax" in cerez
    assert "Expires" not in cerez  # beni hatırla yok: tarayıcı kapanınca biter
    assert all(not c.startswith("remember_token=") for c in cevap.headers.getlist("Set-Cookie"))


@pytest.mark.parametrize("adres", ["/", "/login", "/register", "/health", "/owner/products",
                                   "/yok"])
def test_sayfalar_iframe_icinde_acilmaz(client, adres):
    cevap = client.get(adres)
    assert cevap.headers["X-Frame-Options"] == "DENY"
    assert cevap.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert cevap.headers["X-Content-Type-Options"] == "nosniff"


def test_yalnizca_sohbet_gomme_sayfasi_gomulebilir(client):
    cevap = client.get("/b/isletme-a/embed")  # sayfa SD-08'de gelecek; başlık şimdiden doğru
    assert "X-Frame-Options" not in cevap.headers
    assert cevap.headers["Content-Security-Policy"] == "frame-ancestors *"


@pytest.mark.parametrize("yol, beklenen", [
    ("/b/isletme-a/embed", True), ("/b/isletme-a/embed/", True),
    ("/b/isletme-a", False), ("/b/isletme-a/embed/x", False), ("/owner/embed", False),
    ("/b/../owner/embed", False), ("/b/ISLETME/embed", False),
])
def test_gomulebilir_yol_kurali(yol, beklenen):
    assert gomulebilir_mi(yol) is beklenen
