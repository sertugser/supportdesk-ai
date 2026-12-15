"""İşletme paneli: asistan ayarları (SD-11/A)."""
import re

import pytest
from flask import g

from app.agent import prompt
from app.extensions import db
from app.models import Business
from app.services.accounts import create_user
from tests.sahte_llm import SahteModel, cevap

SIFRE = "Parola123!"
TUM_ARACLAR = ["get_order_status", "create_ticket", "estimate_price", "search_knowledge"]


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    create_user("musteri", SIFRE, "customer")
    create_user("bos_sahip", SIFRE, "owner")
    a = Business(owner_id=sahip_a.id, name="A", slug="isletme-a")
    b = Business(owner_id=sahip_b.id, name="B", slug="isletme-b", tone="formal",
                 never_rules="B'nin gizli kuralı")
    db.session.add_all([a, b])
    db.session.commit()
    return {"a": a.id, "b": b.id}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _form(**ek):
    temel = {"tone": "formal", "working_hours": "Hafta içi 09:00-18:00",
             "routing_rules": "Toptan siparişte kayıt aç.", "never_rules": "İndirim sözü verme.",
             "tools": ["search_knowledge", "create_ticket"]}
    return {**temel, **ek}


def test_sayfa_mevcut_ayarlari_gosterir(app, veri):
    html = _giris(app).get("/owner/agent").get_data(as_text=True)
    assert "Asistan ayarları" in html
    assert re.search(r'<input[^>]*checked[^>]*value="friendly"|<input[^>]*value="friendly"[^>]*checked', html)
    for ad in TUM_ARACLAR:
        assert f'value="{ad}"' in html
    assert "B&#39;nin gizli kuralı" not in html and "B'nin gizli kuralı" not in html


def test_kaydedilir_ve_arac_sirasi_korunur(app, veri):
    cevap_ = _giris(app).post("/owner/agent", data=_form())
    assert cevap_.status_code == 302
    a = db.session.get(Business, veri["a"])
    assert (a.tone, a.working_hours, a.routing_rules, a.never_rules) == (
        "formal", "Hafta içi 09:00-18:00", "Toptan siparişte kayıt aç.", "İndirim sözü verme.")
    assert a.enabled_tools == ["create_ticket", "search_knowledge"]
    b = db.session.get(Business, veri["b"])
    assert b.never_rules == "B'nin gizli kuralı" and b.enabled_tools == TUM_ARACLAR


def test_tum_araclar_kapatilabilir(app, veri):
    _giris(app).post("/owner/agent", data=_form(tools=[]))
    assert db.session.get(Business, veri["a"]).enabled_tools == []


@pytest.mark.parametrize("ek", [
    {"tone": "kaba"}, {"tools": ["get_order_status", "sil_her_seyi"]},
    {"working_hours": "x" * 201}, {"never_rules": "x" * 1001}, {"tone": ""},
])
def test_gecersiz_girdi_kaydedilmez(app, veri, ek):
    cevap_ = _giris(app).post("/owner/agent", data=_form(**ek))
    assert cevap_.status_code == 200
    a = db.session.get(Business, veri["a"])
    assert a.tone == "friendly" and a.enabled_tools == TUM_ARACLAR


@pytest.mark.parametrize("kim, beklenen", [(None, 302), ("musteri", 403), ("bos_sahip", 302)])
def test_yetkisiz_erisim(app, veri, kim, beklenen):
    client = _giris(app, kim) if kim else app.test_client()
    assert client.get("/owner/agent").status_code == beklenen
    assert client.post("/owner/agent", data=_form()).status_code in (302, 403)
    assert db.session.get(Business, veri["a"]).tone == "friendly"


def test_csrf_olmadan_kaydedilmez(app, veri):
    client = _giris(app)
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        assert client.post("/owner/agent", data=_form()).status_code == 400
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
    assert db.session.get(Business, veri["a"]).tone == "friendly"


def test_ayar_sonraki_mesajdan_gecerli(app, veri):
    """Ton ve araç değişikliği bir sonraki sohbet mesajında modele gider."""
    model = SahteModel(cevap("Tamam."))
    app.extensions["llm"] = model
    sahip = _giris(app)
    musteri = _giris(app, "musteri")
    assert musteri.post("/api/b/isletme-a/chat", json={"message": "Merhaba"}).status_code == 200
    ilk = model.istekler[-1]
    assert ilk["tools"] == TUM_ARACLAR and prompt.TON_KURALLARI["friendly"] in ilk["system"]

    sahip.post("/owner/agent", data=_form(tools=["search_knowledge", "create_ticket"]))
    assert musteri.post("/api/b/isletme-a/chat", json={"message": "PL-1 nerede?"}).status_code == 200
    son = model.istekler[-1]
    assert son["tools"] == ["create_ticket", "search_knowledge"]
    assert prompt.TON_KURALLARI["formal"] in son["system"]
    assert "sipariş durumu sorgulanamıyor" in son["system"]
    assert "İndirim sözü verme." in son["system"]


def test_menude_asistan_baglantisi(app, veri):
    assert 'href="/owner/agent"' in _giris(app).get("/owner/products").get_data(as_text=True)
