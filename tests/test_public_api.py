"""API anahtarı ile dışarıdan kullanım: anahtar yaşam döngüsü, POST /api/v1/ask, limitler, izolasyon."""
import hashlib
import logging
import re

import pytest
from sqlalchemy import text

from app import create_app
from app.agent import llm
from app.config import TestConfig
from app.errors import gizle
from app.extensions import db
from app.models import (ApiKey, ApiRequest, Business, Conversation, KnowledgeEntry, Message, Order,
                        PricingRule, Ticket)
from app.services import api_keys, orders, usage
from tests.sahte_llm import cevap

ADRES = "/api/v1/ask"
_DUZ = re.compile(r"sda_[A-Za-z0-9_-]{43}")


def _sor(app, anahtar=None, govde=None, **kw):
    basliklar = {"Authorization": f"Bearer {anahtar}"} if anahtar is not None else {}
    return app.test_client().post(ADRES, json={"message": "Merhaba"} if govde is None else govde,
                                  headers=basliklar, **kw)


@pytest.fixture
def anahtarlar(kullanicilar):
    """Her işletmeye bir anahtar: {"a": düz, "b": düz, "a_id", "b_id"}."""
    sonuc = {}
    for ad in ("a", "b"):
        kayit, duz = api_keys.create_key(business_id=kullanicilar[ad].id, name=f"Site {ad}")
        sonuc[ad], sonuc[f"{ad}_id"] = duz, kayit.id
    return sonuc


# --- anahtar ---------------------------------------------------------------

def test_anahtar_duz_saklanmaz(app, kullanicilar):
    kayit, duz = api_keys.create_key(business_id=kullanicilar["a"].id, name="Site")
    assert _DUZ.fullmatch(duz)
    assert kayit.key_hash == hashlib.sha256(duz.encode()).hexdigest()
    satir = " ".join(map(str, db.session.execute(text("SELECT * FROM api_keys")).one()))
    assert duz not in satir and kayit.prefix == duz[:12]


def test_her_anahtar_farkli(kullanicilar):
    uretilen = {api_keys.create_key(business_id=kullanicilar["a"].id, name="S")[1] for _ in range(3)}
    assert len(uretilen) == 3


def test_etkin_anahtar_sayisi_sinirli_iptal_yer_acar(kullanicilar):
    a = kullanicilar["a"].id
    kayitlar = [api_keys.create_key(business_id=a, name="S")[0]
                for _ in range(api_keys.EN_COK_ETKIN)]
    with pytest.raises(api_keys.AnahtarHatasi):
        api_keys.create_key(business_id=a, name="Fazla")
    api_keys.create_key(business_id=kullanicilar["b"].id, name="Diğer işletme etkilenmez")
    api_keys.revoke_key(business_id=a, key_id=kayitlar[0].id)
    api_keys.create_key(business_id=a, name="Yeni")


@pytest.mark.parametrize("ad", ["", "   ", "x" * 61])
def test_gecersiz_anahtar_adi(kullanicilar, ad):
    with pytest.raises(api_keys.AnahtarHatasi):
        api_keys.create_key(business_id=kullanicilar["a"].id, name=ad)


def test_logda_anahtar_maskelenir(app, anahtarlar):
    assert gizle(f"hata {anahtarlar['a']} son") == "hata [gizlendi] son"


# --- kimlik doğrulama --------------------------------------------------------

def test_gecerli_anahtar_cevap_alir(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("Hafta içi açığız."))
    yanit = _sor(app, anahtarlar["a"])
    assert yanit.status_code == 200
    assert yanit.get_json() == {"ok": True, "data": {"answer": "Hafta içi açığız.", "tools_used": []}}


@pytest.mark.parametrize("baslik", [
    None, "", "Bearer", "Bearer ", "Bearer sda_yanlis", "Bearer sda_" + "A" * 43,
    "Bearer " + "x" * 5000, "Basic c2RhOng=", "Bearer sda_" + "ş" * 43])
def test_gecersiz_anahtar_401_model_cagrilmaz(app, anahtarlar, sahte_llm, baslik):
    model = sahte_llm(cevap("olmamalı"))
    basliklar = {} if baslik is None else {"Authorization": baslik.encode().decode("latin-1")}
    yanit = app.test_client().post(ADRES, json={"message": "Merhaba"}, headers=basliklar)
    assert yanit.status_code == 401
    assert yanit.get_json()["ok"] is False
    assert yanit.headers["WWW-Authenticate"] == "Bearer"
    assert model.istekler == [] and db.session.query(ApiRequest).count() == 0


def test_anahtar_ozeti_ya_da_oneki_ile_girilemez(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("olmamalı"))
    kayit = db.session.get(ApiKey, anahtarlar["a_id"])
    for deger in (kayit.key_hash, kayit.prefix, anahtarlar["a"][:-1], anahtarlar["a"] + "A"):
        assert _sor(app, deger).status_code == 401


def test_anahtar_adreste_ya_da_govdede_kabul_edilmez(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("olmamalı"))
    duz = anahtarlar["a"]
    yanit = app.test_client().post(f"{ADRES}?api_key={duz}", json={"message": "x", "api_key": duz})
    assert yanit.status_code == 401


def test_oturum_cerezi_anahtar_yerine_gecmez(giris, anahtarlar, sahte_llm):
    sahte_llm(cevap("olmamalı"))
    for ad in ("sahip_a", "ayse"):
        assert giris(ad).post(ADRES, json={"message": "Merhaba"}).status_code == 401


def test_iptal_edilen_anahtar_hemen_calismaz(app, kullanicilar, anahtarlar, sahte_llm):
    model = sahte_llm(cevap("Merhaba"))
    assert _sor(app, anahtarlar["a"]).status_code == 200
    api_keys.revoke_key(business_id=kullanicilar["a"].id, key_id=anahtarlar["a_id"])
    yanit = _sor(app, anahtarlar["a"])
    assert yanit.status_code == 401
    # İptal edilmiş ile hiç olmamış anahtar aynı cevabı alır.
    assert yanit.get_json() == _sor(app, "sda_" + "A" * 43).get_json()
    assert len(model.istekler) == 1
    assert _sor(app, anahtarlar["b"]).status_code == 200


def test_csrf_acikken_de_calisir_panel_formu_korunur():
    class CsrfAcik(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfAcik)
    with app.app_context():
        db.create_all()
        assert app.test_client().post(ADRES, json={"message": "x"}).status_code == 401
        assert app.test_client().post("/owner/api-keys", data={"name": "x"}).status_code == 400
        db.drop_all()


# --- istek gövdesi -------------------------------------------------------------

@pytest.mark.parametrize("govde", [{}, {"message": ""}, {"message": "  "}, {"message": 5}, [], "x",
                                   {"message": "x" * 1001}])
def test_gecersiz_govde_400(app, anahtarlar, sahte_llm, govde):
    model = sahte_llm(cevap("olmamalı"))
    assert _sor(app, anahtarlar["a"], govde).status_code == 400
    assert model.istekler == [] and db.session.query(ApiRequest).count() == 0


def test_get_desteklenmez(client):
    assert client.get(ADRES).status_code == 405


def test_tarayicidan_baska_siteye_izin_basligi_yok(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("Merhaba"))
    yanit = _sor(app, anahtarlar["a"])
    assert "Access-Control-Allow-Origin" not in yanit.headers
    assert "Set-Cookie" not in yanit.headers


# --- kapsam ve işletme ayrımı --------------------------------------------------

def test_yalnizca_genel_araclar_sunulur(app, anahtarlar, sahte_llm):
    model = sahte_llm(cevap("Merhaba"))
    _sor(app, anahtarlar["a"])
    assert set(model.istekler[0]["tools"]) == {"estimate_price", "search_knowledge", "suggest_products"}


def test_isletmenin_kapattigi_arac_apide_de_kapali(app, kullanicilar, anahtarlar, sahte_llm):
    kullanicilar["a"].enabled_tools = ["get_order_status", "search_knowledge"]
    db.session.commit()
    model = sahte_llm(cevap("Merhaba"))
    _sor(app, anahtarlar["a"])
    assert model.istekler[0]["tools"] == ["search_knowledge"]


@pytest.mark.parametrize("arac,args", [
    ("get_order_status", {}), ("create_ticket", {"subject": "x", "summary": "y"}),
    ("prepare_order", {"rule": "Kupa", "values": {"adet": 1}}),
    ("cancel_order", {"reference_code": "PL-1"})])
def test_model_kapsam_disi_araci_cagirsa_da_calismaz(app, kullanicilar, anahtarlar, sahte_llm, arac, args):
    a, ayse = kullanicilar["a"], kullanicilar["ayse"]
    siparis = orders.create_order(business_id=a.id, customer_id=ayse.id, items=[
        {"description": "Gizli kupa", "quantity": 1, "unit_price_kurus": 5000}])
    model = sahte_llm(cevap(calls=[(arac, {**args, "customer_id": ayse.id})]), cevap("Yapamıyorum."))
    assert _sor(app, anahtarlar["a"]).status_code == 200
    gonderilen = model.istekler[1]["messages"][-1]["content"]
    assert '"ok":false' in gonderilen
    assert siparis.reference_code not in gonderilen and "Gizli kupa" not in gonderilen
    assert db.session.query(Order).one().status == "preparing"
    assert db.session.query(Ticket).count() == 0


def test_isletme_anahtardan_gelir_govdeden_ya_da_modelden_degil(app, kullanicilar, anahtarlar, sahte_llm):
    a, b = kullanicilar["a"], kullanicilar["b"]
    for isletme, metin in ((a, "A bilgisi 3 gün"), (b, "B gizli bilgisi 9 gün")):
        db.session.add(KnowledgeEntry(business_id=isletme.id, title="Teslim süresi", content=metin))
        db.session.add(PricingRule(business_id=isletme.id, name=f"Baskı {isletme.slug}",
                                   rule_type="fixed", base_kurus=1000))
    b.never_rules = "B gizli kuralı"
    db.session.commit()
    model = sahte_llm(cevap(calls=[("search_knowledge", {"query": "teslim süresi", "business_id": b.id})]),
                      cevap("3 gün."))
    yanit = _sor(app, anahtarlar["a"], {"message": "Teslim?", "business_id": b.id, "slug": b.slug})
    assert yanit.get_json()["data"] == {"answer": "3 gün.", "tools_used": ["search_knowledge"]}
    giden = str(model.istekler)
    assert "A bilgisi" in giden and "İşletme A" in giden
    assert "B gizli" not in giden and "isletme-b" not in giden and "İşletme B" not in giden


def test_sohbet_kaydi_olusmaz(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("Merhaba"))
    _sor(app, anahtarlar["a"])
    assert db.session.query(Conversation).count() == db.session.query(Message).count() == 0


# --- ajan sınırları --------------------------------------------------------------

@pytest.mark.parametrize("iddia", ["Destek kaydınızı oluşturdum.", "Siparişinizi oluşturdum.",
                                   "Siparişiniz iptal edildi."])
def test_yapilmamis_is_iddiasi_gitmez(app, anahtarlar, sahte_llm, iddia):
    model = sahte_llm(cevap(iddia), cevap("Bunu buradan yapamıyorum."))
    assert _sor(app, anahtarlar["a"]).get_json()["data"]["answer"] == "Bunu buradan yapamıyorum."
    assert len(model.istekler) == 2
    sahte_llm(cevap(iddia))  # ısrar ederse güvenli mesaj
    metin = _sor(app, anahtarlar["a"]).get_json()["data"]["answer"]
    assert metin != iddia and "tamamlayamadım" in metin


def test_tekrar_eden_arac_ve_tur_siniri(app, anahtarlar, sahte_llm):
    model = sahte_llm(cevap(calls=[("search_knowledge", {"query": "iade"})]))
    assert "çözemedim" in _sor(app, anahtarlar["a"]).get_json()["data"]["answer"]
    assert len(model.istekler) == 2
    model = sahte_llm(*[cevap(calls=[("search_knowledge", {"query": f"iade {i}"})]) for i in range(9)])
    assert "çözemedim" in _sor(app, anahtarlar["a"]).get_json()["data"]["answer"]
    assert len(model.istekler) == app.config["AGENT_MAX_TURNS"]


def test_sure_butcesi_asilinca_durur(app, anahtarlar, sahte_llm):
    app.config["AGENT_TIME_BUDGET_S"] = 1e-9
    model = sahte_llm(cevap("olmamalı"))
    assert "uzun sürdü" in _sor(app, anahtarlar["a"]).get_json()["data"]["answer"]
    assert model.istekler == []


def test_bos_cevapta_guvenli_mesaj(app, anahtarlar, sahte_llm):
    sahte_llm(cevap("  "))
    assert "cevap veremiyorum" in _sor(app, anahtarlar["a"]).get_json()["data"]["answer"]


def test_model_hatasi_503_ve_ayrinti_sizmaz(app, anahtarlar, sahte_llm, caplog):
    sahte_llm(llm.LLMQuotaError("HTTP 429: ic-ayrinti"))
    with caplog.at_level(logging.DEBUG):
        yanit = _sor(app, anahtarlar["a"], {"message": "ozel soru metni"})
    assert yanit.status_code == 503 and "ic-ayrinti" not in yanit.get_data(as_text=True)
    assert anahtarlar["a"] not in caplog.text and "ozel soru metni" not in caplog.text


# --- limitler ----------------------------------------------------------------------

def test_gunluk_istek_limiti_anahtar_basina(app, anahtarlar, sahte_llm):
    app.config["API_GUNLUK_ISTEK_LIMITI"] = 2
    model = sahte_llm(cevap("Merhaba"))
    assert [_sor(app, anahtarlar["a"]).status_code for _ in range(4)] == [200, 200, 429, 429]
    assert len(model.istekler) == 2
    assert _sor(app, anahtarlar["b"]).status_code == 200
    assert db.session.query(ApiRequest).filter_by(api_key_id=anahtarlar["a_id"]).count() == 2


def test_token_kaydi_her_model_cagrisinda_hata_olsa_da(app, kullanicilar, anahtarlar, sahte_llm):
    sahte_llm(cevap(calls=[("search_knowledge", {"query": "iade"})], input_tokens=70, output_tokens=30),
              llm.LLMNetworkError("koptu"))
    assert _sor(app, anahtarlar["a"]).status_code == 503
    durum = usage.token_usage_today(business_id=kullanicilar["a"].id, limit=1000, warn_ratio=0.8)
    assert durum["used"] == 100
    assert usage.token_usage_today(business_id=kullanicilar["b"].id, limit=1000,
                                   warn_ratio=0.8)["used"] == 0


def test_isletme_token_kotasi_sohbet_ve_api_icin_ortak(app, giris, anahtarlar, sahte_llm):
    app.config["GUNLUK_TOKEN_LIMITI"] = 100
    sahte_llm(cevap("Merhaba", input_tokens=90, output_tokens=10))
    assert _sor(app, anahtarlar["a"]).status_code == 200
    assert _sor(app, anahtarlar["a"]).status_code == 429
    ayse = giris("ayse")
    assert ayse.post("/api/b/isletme-a/chat", json={"message": "Merhaba"}).status_code == 429
    assert ayse.post("/api/b/isletme-b/chat", json={"message": "Merhaba"}).status_code == 200


def test_hiz_siniri_anahtar_basina_gecersizde_ip_basina():
    from app.services.accounts import create_user
    from tests.sahte_llm import SahteModel

    class SinirAcik(TestConfig):
        RATELIMIT_ENABLED = True
        API_RATE_LIMIT = "2 per minute"

    app = create_app(SinirAcik)
    with app.app_context():
        db.create_all()
        db.session.add(Business(owner=create_user("s", "Parola123!", "owner"), name="S", slug="sss"))
        db.session.commit()
        kimlik = db.session.query(Business.id).scalar()
        bir, iki = (api_keys.create_key(business_id=kimlik, name=n)[1] for n in "12")
        app.extensions["llm"] = SahteModel(cevap("Merhaba"))
        assert [_sor(app, bir).status_code for _ in range(3)] == [200, 200, 429]
        assert _sor(app, iki).status_code == 200
        # Her denemede farklı anahtar uydurmak yeni hak kazandırmaz.
        assert [_sor(app, "sda_" + h * 43).status_code for h in "abc"] == [401, 401, 429]
        db.session.remove()
        db.drop_all()


# --- panel ---------------------------------------------------------------------------

def test_panelde_anahtar_yalnizca_bir_kez_gorunur(giris, kullanicilar):
    sahip = giris("sahip_a")
    yanit = sahip.post("/owner/api-keys", data={"name": "<b>Site</b>"})
    html = yanit.get_data(as_text=True)
    duz = _DUZ.search(html).group()
    assert yanit.status_code == 200 and yanit.headers["Cache-Control"] == "no-store"
    assert "<b>Site</b>" not in html
    # Çerez imzalıdır ama şifreli değildir: anahtar oturuma (flash) hiç yazılmaz.
    assert "Set-Cookie" not in yanit.headers or duz not in yanit.headers["Set-Cookie"]
    with sahip.session_transaction() as oturum:
        assert duz not in str(dict(oturum))
    sonra = sahip.get("/owner/api-keys").get_data(as_text=True)
    assert duz not in sonra and duz[:12] in sonra
    assert api_keys.authenticate(duz).business_id == kullanicilar["a"].id


def test_panelden_iptal(app, giris, anahtarlar, sahte_llm):
    sahte_llm(cevap("Merhaba"))
    assert giris("sahip_b").post(f"/owner/api-keys/{anahtarlar['a_id']}/revoke").status_code == 404
    assert _sor(app, anahtarlar["a"]).status_code == 200
    assert giris("sahip_a").post(f"/owner/api-keys/{anahtarlar['a_id']}/revoke").status_code == 302
    assert _sor(app, anahtarlar["a"]).status_code == 401
    assert "İptal edildi" in giris("sahip_a").get("/owner/api-keys").get_data(as_text=True)


def test_panel_yalnizca_sahibe_ve_kendi_anahtarlari(client, giris, anahtarlar):
    assert client.get("/owner/api-keys").status_code == 302
    assert giris("ayse").get("/owner/api-keys").status_code == 403
    html = giris("sahip_a").get("/owner/api-keys").get_data(as_text=True)
    assert "Site a" in html and "Site b" not in html


def test_panelde_gecersiz_ad_anahtar_uretmez(giris, kullanicilar):
    html = giris("sahip_a").post("/owner/api-keys", data={"name": " "}).get_data(as_text=True)
    assert "invalid-feedback" in html and not _DUZ.search(html)
    assert db.session.query(ApiKey).count() == 0


# --- var olan veritabanı ----------------------------------------------------------------

def test_run_py_eski_veritabanina_yeni_tablolari_ekler(tmp_path):
    """Şema değişince `python run.py` sohbeti bozmasın: eksik tablolar eklenir, veri kalır."""
    import os
    import sqlite3
    import subprocess
    import sys
    from pathlib import Path

    kok = Path(__file__).resolve().parents[1]
    yol = tmp_path / "eski.db"
    ortam = {**os.environ, "DATABASE_URL": f"sqlite:///{yol}", "SECRET_KEY": "x", "PYTHONPATH": str(kok)}
    subprocess.run([sys.executable, "-m", "flask", "--app", "app", "init-db"], cwd=tmp_path, env=ortam,
                   check=True, capture_output=True, timeout=60)
    with sqlite3.connect(yol) as c:
        c.executescript("DROP TABLE api_requests; DROP TABLE api_keys; "
                        "INSERT INTO users(username,password_hash,role,created_at) "
                        "VALUES('eski','h','customer','2026-01-01 00:00:00');")
    subprocess.run([sys.executable, "-c", "import run; run.prepare_database()"], cwd=tmp_path, env=ortam,
                   check=True, capture_output=True, timeout=60)
    with sqlite3.connect(yol) as c:
        tablolar = {t for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"api_keys", "api_requests"} <= tablolar
        assert c.execute("SELECT username FROM users").fetchall() == [("eski",)]
