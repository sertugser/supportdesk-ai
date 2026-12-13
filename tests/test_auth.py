"""Kayıt, giriş ve çıkış testleri (SD-01/F)."""
import pytest
from sqlalchemy import text

from app.blueprints.auth import GIRIS_HATASI, guvenli_next
from app.extensions import db
from app.models import User
from app.services.accounts import create_user, kayit_izinli_mi

SIFRE = "guclu-sifre-123"


def kayit_ol(client, username="ayse", password=SIFRE, role="customer", email="", tekrar=None):
    return client.post("/register", data={
        "username": username,
        "email": email,
        "password": password,
        "password_confirm": password if tekrar is None else tekrar,
        "role": role,
    })


def giris_yap(client, username="ayse", password=SIFRE, next_=None):
    adres = "/login" + (f"?next={next_}" if next_ else "")
    return client.post(adres, data={"username": username, "password": password})


@pytest.fixture
def kayitli(app):
    return create_user("ayse", SIFRE, "customer")


# --- Kayıt ---

def test_kayit_kullaniciyi_olusturur_ve_giris_yapar(client):
    yanit = kayit_ol(client, role="owner")
    assert yanit.status_code == 302
    assert yanit.headers["Location"].endswith("/me")

    kullanici = db.session.query(User).filter_by(username="ayse").one()
    assert kullanici.role == "owner"
    # İşletmesi olmayan sahip önce işletmesini oluşturur (SD-02/D).
    hesap = client.get("/me")
    assert hesap.status_code == 302 and hesap.headers["Location"].endswith("/owner/business/new")
    assert client.get("/owner/business/new").status_code == 200


def test_sifre_veritabaninda_hashli(client):
    kayit_ol(client)
    saklanan = db.session.execute(text("SELECT password_hash FROM users WHERE username = 'ayse'")).scalar()
    assert SIFRE not in saklanan
    assert saklanan.startswith(("scrypt:", "pbkdf2:"))
    assert db.session.query(User).filter_by(username="ayse").one().check_password(SIFRE)


def test_ayni_kullanici_adiyla_ikinci_kayit_reddedilir(client, kayitli):
    yanit = kayit_ol(client, username="AYSE")  # büyük/küçük harf farkı da aynı kullanıcı
    assert yanit.status_code == 200
    assert "Bu kullanıcı adı alınmış." in yanit.get_data(as_text=True)
    assert db.session.query(User).count() == 1


@pytest.mark.parametrize("veri", [
    {"password": "kisa123"},                      # 8 karakterden kısa
    {"tekrar": "baska-sifre-123"},                # tekrar eşleşmiyor
    {"username": "ay"},                           # çok kısa
    {"username": "ayşe"},                         # Türkçe karakter
    {"role": "admin"},                            # geçersiz rol
    {"email": "gecersiz-eposta"},
])
def test_gecersiz_kayit_reddedilir(client, veri):
    yanit = kayit_ol(client, **veri)
    assert yanit.status_code == 200
    assert db.session.query(User).count() == 0


def test_kayit_izinli_mi_alan_adi_bossa_herkes(app):
    app.config["IZIN_VERILEN_ALAN_ADI"] = ""
    assert kayit_izinli_mi(None)
    assert kayit_izinli_mi("biri@ornek.com")


def test_kayit_izinli_mi_alan_adi_doluysa_yalnizca_o_alan(app):
    app.config["IZIN_VERILEN_ALAN_ADI"] = "ogrenci.edu.tr"
    assert kayit_izinli_mi("Ali@Ogrenci.edu.tr")
    assert not kayit_izinli_mi("ali@gmail.com")
    assert not kayit_izinli_mi("ali@sahte-ogrenci.edu.tr")
    assert not kayit_izinli_mi("")


def test_alan_adi_disindaki_eposta_ile_kayit_reddedilir(app, client):
    app.config["IZIN_VERILEN_ALAN_ADI"] = "ogrenci.edu.tr"
    yanit = kayit_ol(client, email="ali@gmail.com")
    assert yanit.status_code == 200
    assert db.session.query(User).count() == 0


# --- Giriş ---

def test_dogru_bilgilerle_giris(client, kayitli):
    yanit = giris_yap(client)
    assert yanit.status_code == 302
    assert client.get("/me").status_code == 200


@pytest.mark.parametrize("username,password", [("ayse", "yanlis-sifre"), ("olmayan", SIFRE)])
def test_hatali_giriste_genel_mesaj(client, kayitli, username, password):
    yanit = giris_yap(client, username, password)
    govde = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    assert GIRIS_HATASI in govde
    assert client.get("/me").status_code == 302


def test_cikistan_sonra_korumali_sayfa_girise_yonlendirir(client, kayitli):
    giris_yap(client)
    assert client.get("/me").status_code == 200

    assert client.post("/logout").status_code == 302
    yanit = client.get("/me")
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_cikis_get_ile_yapilamaz(client, kayitli):
    giris_yap(client)
    assert client.get("/logout").status_code == 405
    assert client.get("/me").status_code == 200


# --- Açık yönlendirme ---

def test_guvenli_next_ic_adresi_kabul_eder(client, kayitli):
    yanit = giris_yap(client, next_="/me?sekme=1")
    assert yanit.headers["Location"] == "/me?sekme=1"


@pytest.mark.parametrize("hedef", [
    "https://kotu.example.com/",
    "//kotu.example.com",
    "/\\kotu.example.com",
    "javascript:alert(1)",
    "http:/kotu.example.com",
    "%2F%2Fkotu.example.com",
])
def test_dis_adrese_yonlendirme_engellenir(client, kayitli, hedef):
    yanit = giris_yap(client, next_=hedef)
    assert yanit.status_code == 302
    assert yanit.headers["Location"] == "/me"


@pytest.mark.parametrize("hedef", ["/me", "/b/printlab-3d"])
def test_guvenli_next_birim(hedef):
    assert guvenli_next(hedef) == hedef


@pytest.mark.parametrize("hedef", [None, "", "me", "//x.com", "/\\x.com", "https://x.com", "/a\nb"])
def test_guvenli_next_reddeder(hedef):
    assert guvenli_next(hedef) is None
