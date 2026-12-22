"""Cevaplara olumlu / olumsuz geri bildirim (SD-11/C)."""
import re
from pathlib import Path

import pytest
from flask import g

from app.agent import llm
from app.extensions import db
from app.models import Business, Feedback, Message
from app.services import feedback
from app.services.accounts import create_user
from tests.sahte_llm import SahteModel

SIFRE = "Parola123!"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def _metin(html):
    """Etiketleri atılmış, boşlukları tek boşluğa indirilmiş sayfa metni (ekran okuyucu metni dahil)."""
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def _cevap(text):
    mesaj = {"role": "assistant", "content": text, "tool_calls": [], "provider": "sahte",
             "raw": {"text": text}}
    return llm.LLMResponse(text, [], mesaj, 10, 5, 100, "sahte")


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip = create_user("sahip_a", SIFRE, "owner")
    sahip_b = create_user("sahip_b", SIFRE, "owner")
    ayse, mehmet = create_user("ayse", SIFRE, "customer"), create_user("mehmet", SIFRE, "customer")
    a = Business(owner_id=sahip.id, name="A", slug="isletme-a")
    b = Business(owner_id=sahip_b.id, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    app.extensions["llm"] = SahteModel(_cevap("Teslim 3 iş günüdür."))
    return {"a": a.id, "b": b.id, "ayse": ayse.id, "mehmet": mehmet.id}


def _giris(app, ad="ayse"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _sor(client, slug="isletme-a"):
    cevap = client.post(f"/api/b/{slug}/chat", json={"message": "Teslim ne kadar?"})
    assert cevap.status_code == 200
    return cevap.get_json()["data"]


def _oyla(client, mesaj_id, oy, slug="isletme-a"):
    return client.post(f"/api/b/{slug}/feedback", json={"message_id": mesaj_id, "rating": oy})


def test_sohbet_cevabi_mesaj_kimligini_dondurur(app, veri):
    veri_ = _sor(_giris(app))
    mesaj = db.session.get(Message, veri_["message_id"])
    assert (mesaj.role, mesaj.content) == ("assistant", "Teslim 3 iş günüdür.")


def test_oy_kaydedilir_ve_guncellenir(app, veri):
    client = _giris(app)
    mesaj_id = _sor(client)["message_id"]
    cevap = _oyla(client, mesaj_id, -1)
    assert cevap.get_json() == {"ok": True, "data": {"message_id": mesaj_id, "rating": -1}}
    _oyla(client, mesaj_id, 1)
    [oy] = db.session.query(Feedback).all()
    assert (oy.message_id, oy.rating, oy.business_id, oy.customer_id) == (
        mesaj_id, 1, veri["a"], veri["ayse"])


@pytest.mark.parametrize("govde", [
    {"message_id": 1, "rating": 2}, {"message_id": 1, "rating": True}, {"message_id": "1", "rating": 1},
    {"message_id": 0, "rating": 1}, {"rating": 1}, [], {"message_id": 1, "rating": "1"},
])
def test_gecersiz_girdi_400(app, veri, govde):
    client = _giris(app)
    _sor(client)
    assert client.post("/api/b/isletme-a/feedback", json=govde).status_code == 400
    assert db.session.query(Feedback).count() == 0


def test_baskasinin_ya_da_uygun_olmayan_mesaj_404(app, veri):
    ayse = _giris(app)
    mesaj_id = _sor(ayse)["message_id"]
    soru_id = mesaj_id - 1
    assert _oyla(_giris(app, "mehmet"), mesaj_id, -1).status_code == 404  # başka müşteri
    assert _oyla(ayse, mesaj_id, -1, slug="isletme-b").status_code == 404  # başka işletme
    assert _oyla(ayse, soru_id, -1).status_code == 404  # müşterinin kendi sorusu
    assert _oyla(ayse, 10**6, -1).status_code == 404
    assert _oyla(ayse, mesaj_id, -1, slug="yok").status_code == 404
    assert db.session.query(Feedback).count() == 0


def test_duzeltilip_gonderilmeyen_cevaba_oy_verilemez(app, veri):
    ayse = _giris(app)
    mesaj_id = _sor(ayse)["message_id"]
    m = db.session.get(Message, mesaj_id)
    db.session.add(Message(business_id=m.business_id, conversation_id=m.conversation_id,
                           role="assistant", content="Düzeltilmiş cevap."))
    db.session.commit()
    assert _oyla(ayse, mesaj_id, -1).status_code == 404
    assert _oyla(ayse, mesaj_id + 1, -1).status_code == 200


@pytest.mark.parametrize("kim, kod", [(None, 401), ("sahip_a", 403)])
def test_yetki(app, veri, kim, kod):
    mesaj_id = _sor(_giris(app))["message_id"]
    client = _giris(app, kim) if kim else app.test_client()
    assert _oyla(client, mesaj_id, -1).status_code == kod


def test_csrf_gerekli(app, veri):
    client = _giris(app)
    mesaj_id = _sor(client)["message_id"]
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        assert _oyla(client, mesaj_id, -1).status_code == 400
    finally:
        app.config["WTF_CSRF_ENABLED"] = False


def test_panelde_olumsuz_cevaplar(app, veri):
    ayse = _giris(app)
    iyi = _sor(ayse)["message_id"]
    kotu = _sor(ayse)["message_id"]
    _oyla(ayse, iyi, 1)
    _oyla(ayse, kotu, -1)
    assert feedback.counts(business_id=veri["a"]) == {"olumlu": 1, "olumsuz": 1}
    [satir] = feedback.list_negative(business_id=veri["a"])
    assert (satir["cevap"].id, satir["soru"].content) == (kotu, "Teslim ne kadar?")
    sahip = _giris(app, "sahip_a")
    html = sahip.get("/owner/conversations/feedback").get_data(as_text=True)
    assert "Teslim ne kadar?" in html and "Teslim 3 iş günüdür." in html
    assert f'/owner/conversations/{satir["konusma_id"]}' in html
    assert "Müşteri oyları: olumlu oy 1 · olumsuz oy 1" in _metin(html)
    assert "<title>Beğenilmeyen cevaplar · SupportDesk AI</title>" in html
    detay = sahip.get(f'/owner/conversations/{satir["konusma_id"]}').get_data(as_text=True)
    assert "Müşteri oyu: faydalı değil" in _metin(detay)
    bos = _giris(app, "sahip_b").get("/owner/conversations/feedback").get_data(as_text=True)
    assert "Henüz beğenilmeyen cevap yok." in bos and "Teslim ne kadar?" not in bos
    assert "Müşteri oyları: olumlu oy 0 · olumsuz oy 0" in _metin(bos)


def test_panelde_emoji_yok(app, veri):
    ayse = _giris(app)
    iyi, kotu = _sor(ayse), _sor(ayse)
    _oyla(ayse, iyi["message_id"], 1)
    _oyla(ayse, kotu["message_id"], -1)
    sahip = _giris(app, "sahip_a")
    iyi_yol, kotu_yol = (f"/owner/conversations/{v['conversation_id']}" for v in (iyi, kotu))
    sayfalar = {yol: sahip.get(yol).get_data(as_text=True) for yol in (
        "/owner/conversations", iyi_yol, kotu_yol, "/owner/conversations/feedback",
        "/owner/conversations/unanswered")}
    for yol, html in sayfalar.items():
        assert not EMOJI.search(html), yol
    assert "Beğenilmeyen cevaplar" in sayfalar["/owner/conversations"]
    assert "Müşteri oyu: faydalı" in _metin(sayfalar[iyi_yol])
    assert "faydalı değil" not in _metin(sayfalar[iyi_yol])  # olumlu sayfada olumsuz oy metni yok
    assert "Müşteri oyu: faydalı değil" in _metin(sayfalar[kotu_yol])


def test_gecmisteki_cevaplar_kimlik_ve_oy_tasir(app, veri):
    ayse = _giris(app)
    veri_ = _sor(ayse)
    _oyla(ayse, veri_["message_id"], -1)
    html = ayse.get(f"/b/isletme-a?c={veri_['conversation_id']}").get_data(as_text=True)
    assert re.search(rf'data-mesaj-id="{veri_["message_id"]}"\s+data-oy="-1"', html)
    assert 'data-oy-api="/api/b/isletme-a/feedback"' in html


def test_betik_oy_dugmelerini_guvenli_ekler():
    betik = Path("app/static/js/chat.js").read_text(encoding="utf-8")
    assert "oyDugmeleri" in betik and "aria-pressed" in betik
    assert "innerHTML" not in betik
