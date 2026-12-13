"""Hız sınırı ve günlük kullanım sayaçları (SD-12/B)."""
from datetime import datetime

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Business, Conversation, Message, User
from app.services import usage
from app.services.accounts import create_user

SIFRE = "Parola123!"


class SinirAcik(TestConfig):
    RATELIMIT_ENABLED = True
    LOGIN_RATE_LIMIT = "3 per minute"
    REGISTER_RATE_LIMIT = "2 per hour"


@pytest.fixture
def sinirli():
    app = create_app(SinirAcik)
    with app.app_context():
        db.create_all()
        create_user("ayse", SIFRE, "customer")
        yield app
        db.session.remove()
        db.drop_all()


def _giris(client, sifre):
    return client.post("/login", data={"username": "ayse", "password": sifre})


def test_hatali_girisler_sinirda_429_ve_anlasilir_mesaj(sinirli):
    client = sinirli.test_client()
    assert [_giris(client, "yanlis-sifre").status_code for _ in range(3)] == [200, 200, 200]
    cevap = _giris(client, "yanlis-sifre")
    assert cevap.status_code == 429
    assert "Çok fazla deneme" in cevap.get_data(as_text=True)


def test_sinir_asilinca_dogru_sifre_de_beklemeli(sinirli):
    client = sinirli.test_client()
    for _ in range(3):
        _giris(client, "yanlis-sifre")
    assert _giris(client, SIFRE).status_code == 429


def test_basarili_girisler_sinira_sayilmaz(sinirli):
    for _ in range(6):
        assert _giris(sinirli.test_client(), SIFRE).status_code == 302


def test_sinir_ip_basina(sinirli):
    client = sinirli.test_client()
    for _ in range(4):
        _giris(client, "yanlis-sifre")
    cevap = client.post("/login", data={"username": "ayse", "password": SIFRE},
                        environ_base={"REMOTE_ADDR": "10.0.0.2"})
    assert cevap.status_code == 302


def test_giris_sayfasini_gormek_sinira_sayilmaz(sinirli):
    client = sinirli.test_client()
    assert {client.get("/login").status_code for _ in range(10)} == {200}


def test_kayit_sinirinda_basarili_kayitlar_da_sayilir(sinirli):
    def kayit(ad):
        return sinirli.test_client().post("/register", data={
            "username": ad, "password": SIFRE, "password_confirm": SIFRE, "role": "customer"})

    assert [kayit("bir").status_code, kayit("iki").status_code] == [302, 302]
    assert kayit("uc").status_code == 429


# --- günlük sayaçlar ---------------------------------------------------------

# 13 Aralık 2026 12:00 UTC; Türkiye'de gün 12 Aralık 21:00 UTC'de başladı.
SIMDI = datetime(2026, 12, 13, 12, 0)
BUGUN = datetime(2026, 12, 12, 21, 0)
DUN = datetime(2026, 12, 12, 20, 59)


@pytest.fixture
def sayac(app):
    sahip_a = User(username="sahip_a", password_hash="h", role="owner")
    sahip_b = User(username="sahip_b", password_hash="h", role="owner")
    m1 = User(username="m1", password_hash="h", role="customer")
    m2 = User(username="m2", password_hash="h", role="customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b, m1, m2])
    db.session.commit()
    k_a_m1 = Conversation(business_id=a.id, customer_id=m1.id)
    k_a_m2 = Conversation(business_id=a.id, customer_id=m2.id)
    k_b_m1 = Conversation(business_id=b.id, customer_id=m1.id)
    db.session.add_all([k_a_m1, k_a_m2, k_b_m1])
    db.session.commit()

    def mesaj(konusma, rol, zaman, girdi=None, cikti=None):
        db.session.add(Message(business_id=konusma.business_id, conversation_id=konusma.id,
                               role=rol, created_at=zaman, input_tokens=girdi,
                               output_tokens=cikti))

    mesaj(k_a_m1, "user", BUGUN)
    mesaj(k_a_m1, "user", SIMDI)
    mesaj(k_a_m1, "user", DUN, girdi=5000)        # dün: sayılmaz
    mesaj(k_a_m1, "assistant", SIMDI, 700, 100)   # soru değil, token sayılır
    mesaj(k_a_m1, "tool", SIMDI)
    mesaj(k_a_m2, "user", SIMDI, 50)              # başka müşteri
    mesaj(k_b_m1, "user", SIMDI, 9000, 9000)      # başka işletme
    db.session.commit()
    return {"a": a.id, "b": b.id, "m1": m1.id, "m2": m2.id}


def test_musterinin_bugunku_soru_sayisi(sayac):
    assert usage.count_customer_messages_today(
        business_id=sayac["a"], customer_id=sayac["m1"], now=SIMDI) == 2


@pytest.mark.parametrize("limit,beklenen", [(3, False), (2, True), (1, True)])
def test_gunluk_mesaj_limiti(sayac, limit, beklenen):
    assert usage.message_limit_reached(
        business_id=sayac["a"], customer_id=sayac["m1"], limit=limit, now=SIMDI) is beklenen


@pytest.mark.parametrize("limit,uyari,asildi", [
    (2000, False, False),
    (1000, True, False),   # 850 / 1000 >= 0.8
    (850, True, True),
])
def test_isletmenin_gunluk_token_sayaci(sayac, limit, uyari, asildi):
    assert usage.token_usage_today(
        business_id=sayac["a"], limit=limit, warn_ratio=0.8, now=SIMDI
    ) == {"used": 850, "limit": limit, "warning": uyari, "exceeded": asildi}


def test_limit_degerleri_ayar_dosyasindan(app):
    assert app.config["GUNLUK_MESAJ_LIMITI"] > 0
    assert app.config["GUNLUK_TOKEN_LIMITI"] > 0
    assert 0 < app.config["TOKEN_UYARI_ORANI"] <= 1
