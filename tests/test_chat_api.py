"""Sohbet API'si (SD-04/B). Ajan sahte: gerçek modele istek atılmaz."""
import logging

import pytest
from flask import g

from app import create_app
from app.agent import llm
from app.config import TestConfig
from app.extensions import db
from app.models import Business, Conversation, Message
from app.services.accounts import create_user

SIFRE = "Parola123!"


class SahteAjan:
    def __init__(self, sonuc=("Siparişiniz kargoda.", ["get_order_status"])):
        self.sonuc = sonuc
        self.cagrilar = []

    def __call__(self, business, customer, conversation, message):
        self.cagrilar.append((business.slug, customer.username, conversation.id, message))
        if isinstance(self.sonuc, Exception):
            raise self.sonuc
        return self.sonuc


def _hazirla(app):
    # Testte uygulama bağlamı istekler arasında açık kalır ve Flask-Login ilk
    # kullanıcıyı g'de saklar; gerçek sunucudaki gibi her istek temiz başlasın.
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a = create_user("sahip_a", SIFRE, "owner")
    sahip_b = create_user("sahip_b", SIFRE, "owner")
    m1 = create_user("m1", SIFRE, "customer")
    m2 = create_user("m2", SIFRE, "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    app.extensions["run_agent"] = SahteAjan()
    return {"a": a.id, "b": b.id, "m1": m1.id, "m2": m2.id}


@pytest.fixture
def veri(app):
    return _hazirla(app)


def _giris(app, ad="m1"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _sor(client, mesaj="Siparişim nerede?", slug="isletme-a", **ek):
    return client.post(f"/api/b/{slug}/chat", json={"message": mesaj, **ek})


def _mesajlar():
    return db.session.query(Message).order_by(Message.id).all()


def test_iki_istemci_ayri_kullanicidir(app, veri):
    """Kontrol: aşağıdaki sahiplik testleri gerçekten ikinci kullanıcıyla çalışıyor."""
    _sor(_giris(app, "m1"))
    _sor(_giris(app, "m2"))
    assert [c[1] for c in app.extensions["run_agent"].cagrilar] == ["m1", "m2"]


def test_cevap_ve_araclar_doner_mesaj_kaydedilir(app, veri):
    cevap = _sor(_giris(app), "  Siparişim nerede?  ")
    assert cevap.status_code == 200
    konusma = db.session.query(Conversation).one()
    assert cevap.get_json() == {"ok": True, "data": {
        "conversation_id": konusma.id, "message_id": None, "answer": "Siparişiniz kargoda.",
        "tools_used": ["get_order_status"], "cards": [], "steps": []}}  # sahte ajan cevabı kaydetmez
    assert (konusma.business_id, konusma.customer_id) == (veri["a"], veri["m1"])
    assert konusma.title == "Siparişim nerede?"
    [mesaj] = _mesajlar()
    assert (mesaj.role, mesaj.content, mesaj.business_id) == ("user", "Siparişim nerede?", veri["a"])
    assert app.extensions["run_agent"].cagrilar == [
        ("isletme-a", "m1", konusma.id, "Siparişim nerede?")]


def test_ayni_konusmaya_devam_edilir(app, veri):
    client = _giris(app)
    kimlik = _sor(client).get_json()["data"]["conversation_id"]
    assert _sor(client, "Ne zaman gelir?", conversation_id=kimlik).status_code == 200
    assert db.session.query(Conversation).count() == 1
    assert [m.content for m in _mesajlar()] == ["Siparişim nerede?", "Ne zaman gelir?"]


def test_girissiz_401(app, veri):
    cevap = _sor(app.test_client())
    assert cevap.status_code == 401
    assert cevap.get_json()["ok"] is False


def test_isletme_sahibi_403(app, veri):
    assert _sor(_giris(app, "sahip_a")).status_code == 403
    assert _mesajlar() == []


def test_olmayan_isletme_404(app, veri):
    assert _sor(_giris(app), slug="yok").status_code == 404


@pytest.mark.parametrize("musteri,slug", [("m2", "isletme-a"), ("m1", "isletme-b")])
def test_baskasinin_ya_da_baska_isletmenin_konusmasi_404(app, veri, musteri, slug):
    kimlik = _sor(_giris(app)).get_json()["data"]["conversation_id"]
    cevap = _sor(_giris(app, musteri), "bana da göster", slug=slug, conversation_id=kimlik)
    assert cevap.status_code == 404
    assert len(_mesajlar()) == 1
    assert len(app.extensions["run_agent"].cagrilar) == 1


def test_govdedeki_kimlik_alanlari_yoksayilir(app, veri):
    cevap = _sor(_giris(app), business_id=veri["b"], customer_id=veri["m2"])
    assert cevap.status_code == 200
    konusma = db.session.query(Conversation).one()
    assert (konusma.business_id, konusma.customer_id) == (veri["a"], veri["m1"])


@pytest.mark.parametrize("govde", [
    {}, {"message": ""}, {"message": "   "}, {"message": 5}, {"message": "a" * 1001},
    {"message": "x", "conversation_id": "1"}, {"message": "x", "conversation_id": True},
    {"message": "x", "conversation_id": -1}, ["liste"], None,
])
def test_gecersiz_girdi_400_ve_tek_bicim(app, veri, govde):
    cevap = _giris(app).post("/api/b/isletme-a/chat", json=govde)
    assert cevap.status_code == 400
    assert cevap.get_json()["error"]["code"] == 400
    assert cevap.get_json()["error"]["message"]
    assert _mesajlar() == []


def test_gunluk_soru_limiti_429(app, veri):
    app.config["GUNLUK_MESAJ_LIMITI"] = 2
    client = _giris(app)
    assert [_sor(client).status_code for _ in range(2)] == [200, 200]
    cevap = _sor(client)
    assert cevap.status_code == 429
    assert "Günlük soru hakkınız" in cevap.get_json()["error"]["message"]
    assert len(_mesajlar()) == 2


def test_isletmenin_token_kotasi_dolunca_429(app, veri, caplog):
    app.config["GUNLUK_TOKEN_LIMITI"] = 100
    konusma = Conversation(business_id=veri["a"], customer_id=veri["m2"])
    db.session.add(konusma)
    db.session.commit()
    db.session.add(Message(business_id=veri["a"], conversation_id=konusma.id, role="assistant",
                           input_tokens=85))
    db.session.commit()
    client = _giris(app)
    with caplog.at_level(logging.WARNING):
        assert _sor(client).status_code == 200  # %85: uyarı, henüz aşılmadı
    assert "token" in caplog.text
    db.session.query(Message).filter_by(role="assistant").update({"input_tokens": 100})
    db.session.commit()
    assert _sor(client).status_code == 429


def test_ajan_henuz_yoksa_503_ve_kayit_yok(app, veri, monkeypatch):
    # SD-05/D ile loop.py geldi; modülün yüklenemediği durum taklit edilir.
    from app.blueprints import chat as chat_modulu

    def yok(ad):
        raise ModuleNotFoundError(f"No module named {ad!r}", name=ad)

    del app.extensions["run_agent"]
    monkeypatch.setattr(chat_modulu.importlib, "import_module", yok)
    cevap = _sor(_giris(app))
    assert cevap.status_code == 503
    assert "kullanılamıyor" in cevap.get_json()["error"]["message"]
    assert _mesajlar() == []


def test_gercek_ajan_dongusu_kullanilir(app):
    from app.agent import loop
    from app.blueprints.chat import _ajan

    assert _ajan() is loop.run_agent


def test_model_hatasinda_503_uydurma_cevap_yok(app, veri, caplog):
    app.extensions["run_agent"] = SahteAjan(llm.LLMQuotaError("HTTP 429: ic-detay"))
    with caplog.at_level(logging.ERROR):
        cevap = _sor(_giris(app))
    assert cevap.status_code == 503
    assert cevap.get_json()["error"]["message"] == llm.LLMError.user_message
    assert "ic-detay" not in cevap.get_data(as_text=True)
    assert "llm" in caplog.text and "LLMQuotaError" in caplog.text
    assert [m.role for m in _mesajlar()] == ["user"]


def test_beklenmeyen_hata_500_json(app, veri):
    app.extensions["run_agent"] = SahteAjan(RuntimeError("ic-detay"))
    cevap = _sor(_giris(app))
    assert cevap.status_code == 500
    assert cevap.get_json()["ok"] is False
    assert "ic-detay" not in cevap.get_data(as_text=True)


def test_csrf_belirteci_basliktan_kabul_edilir():
    class CsrfAcik(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfAcik)
    with app.app_context():
        db.create_all()
        veri = _hazirla(app)
        app.config["WTF_CSRF_ENABLED"] = False
        client = _giris(app)
        app.config["WTF_CSRF_ENABLED"] = True
        assert _sor(client).status_code == 400
        sayfa = client.get("/me").get_data(as_text=True)
        belirtec = sayfa.split('name="csrf_token" value="')[1].split('"')[0]
        cevap = client.post("/api/b/isletme-a/chat", json={"message": "merhaba"},
                            headers={"X-CSRFToken": belirtec})
        assert cevap.status_code == 200
        assert veri["a"]
        db.session.remove()
        db.drop_all()


def test_kullanici_basina_hiz_siniri():
    class SinirAcik(TestConfig):
        RATELIMIT_ENABLED = True
        CHAT_RATE_LIMIT = "2 per minute"

    app = create_app(SinirAcik)
    with app.app_context():
        db.create_all()
        _hazirla(app)
        client = _giris(app)
        assert [_sor(client).status_code for _ in range(3)] == [200, 200, 429]
        assert _sor(_giris(app, "m2")).status_code == 200
        db.session.remove()
        db.drop_all()


def test_gecmis_servisi_yalnizca_sahibine(app, veri):
    from app.services import conversations

    kimlik = _sor(_giris(app)).get_json()["data"]["conversation_id"]
    db.session.add(Message(business_id=veri["a"], conversation_id=kimlik, role="assistant",
                           content="cevap"))
    db.session.commit()
    kendi = conversations.history(business_id=veri["a"], customer_id=veri["m1"],
                                  conversation_id=kimlik, limit=10)
    assert [(m.role, m.content) for m in kendi] == [("user", "Siparişim nerede?"),
                                                     ("assistant", "cevap")]
    assert conversations.history(business_id=veri["a"], customer_id=veri["m2"],
                                 conversation_id=kimlik, limit=10) == []
    assert len(conversations.history(business_id=veri["a"], customer_id=veri["m1"],
                                     conversation_id=kimlik, limit=1)) == 1


