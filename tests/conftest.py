"""Ortak test altyapısı (SD-13/A).

Fixture'lar:
- app, client: bellekte SQLite ile uygulama ve istemci (her test temiz veritabanı)
- kullanicilar: iki işletme (sahipleriyle) ve iki müşteri
- giris: giris("ayse") -> o kullanıcıyla giriş yapmış test istemcisi
- sahte_llm: sahte_llm(cevap(...), ...) -> uygulamaya sahte model takar

Her testte otomatik:
- Ağ kapalıdır: yerel adres dışına bağlantı denemesi hata verir. Testler gerçek
  yapay zekâ API'sine istek atamaz (yanlışlıkla bile).
- Şifre hash'i hızlı yöntemle üretilir (pbkdf2, düşük tur): scrypt her hash'te
  ~0,13 sn sürdüğü için test süresini katlıyordu. Uygulamanın gerçek varsayılanı
  @pytest.mark.gercek_sifre ile işaretli testte doğrulanır.
- Adında "pricing" geçen test dosyaları "fiyat" işaretini alır:
  pytest -m fiyat  -> fiyat motoru testlerini toplu çalıştırır.
"""
import ipaddress
import socket
from functools import partial

import pytest
from flask import g
from werkzeug.security import generate_password_hash

from app import create_app
from app.config import TestConfig
from app.extensions import db

TEST_SIFRESI = "Parola123!"


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


# --- otomatik korumalar ---

_gercek_baglan = socket.socket.connect


def _yerel_mi(adres):
    try:
        host = adres[0] if isinstance(adres, tuple) else adres
        return ipaddress.ip_address(socket.gethostbyname(host)).is_loopback
    except (OSError, ValueError, TypeError):
        return False


@pytest.fixture(autouse=True)
def ag_kapali(monkeypatch):
    def baglan(sok, adres, *args, **kwargs):
        if sok.family == getattr(socket, "AF_UNIX", None) or _yerel_mi(adres):
            return _gercek_baglan(sok, adres, *args, **kwargs)
        raise RuntimeError(f"Testte ağ erişimi kapalı: {adres!r}")

    monkeypatch.setattr(socket.socket, "connect", baglan)


@pytest.fixture(autouse=True)
def hizli_sifre(request, monkeypatch):
    if request.node.get_closest_marker("gercek_sifre"):
        return
    import app.models.user as kullanici_modeli

    monkeypatch.setattr(kullanici_modeli, "generate_password_hash",
                        partial(generate_password_hash, method="pbkdf2:sha256:1000"))


def pytest_configure(config):
    config.addinivalue_line("markers", "fiyat: fiyat motoru ve fiyat kuralı testleri")
    config.addinivalue_line("markers", "gercek_sifre: hızlı şifre hash'i kapalı, uygulamanın kendi yöntemi")


def pytest_collection_modifyitems(items):
    for item in items:
        if "pricing" in item.path.name:
            item.add_marker(pytest.mark.fiyat)


# --- kullanıcılar ve giriş ---

@pytest.fixture
def kullanicilar(app):
    """İki işletme ve iki müşteri. Dönen sözlükte nesneler ve kimlikler vardır."""
    from app.models import Business
    from app.services.accounts import create_user

    sahip_a = create_user("sahip_a", TEST_SIFRESI, "owner")
    sahip_b = create_user("sahip_b", TEST_SIFRESI, "owner")
    ayse = create_user("ayse", TEST_SIFRESI, "customer")
    mehmet = create_user("mehmet", TEST_SIFRESI, "customer")
    a = Business(owner=sahip_a, name="İşletme A", slug="isletme-a")
    b = Business(owner=sahip_b, name="İşletme B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    return {"a": a, "b": b, "sahip_a": sahip_a, "sahip_b": sahip_b, "ayse": ayse, "mehmet": mehmet}


@pytest.fixture
def giris(app):
    """giris("ayse") -> o kullanıcıyla giriş yapmış yeni istemci."""
    def temiz_baslat():  # testte uygulama bağlamı istekler arasında paylaşılır
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)

    def _giris(ad, sifre=TEST_SIFRESI):
        istemci = app.test_client()
        cevap = istemci.post("/login", data={"username": ad, "password": sifre})
        assert cevap.status_code == 302, f"{ad} giriş yapamadı"
        return istemci

    return _giris


@pytest.fixture
def sahte_llm(app):
    """sahte_llm(cevap(...), ...) -> SahteModel; ajan bu modeli kullanır."""
    from tests.sahte_llm import SahteModel

    def _tak(*cevaplar):
        model = SahteModel(*cevaplar)
        app.extensions["llm"] = model
        return model

    return _tak
