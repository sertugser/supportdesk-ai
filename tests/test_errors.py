"""Merkezi hata yönetimi ve loglama (SD-12/C)."""
import logging

import pytest
from flask import abort

from app import create_app
from app.config import TestConfig
from app.errors import gizle
from app.extensions import db
from app.models import User

GIZLI_DETAY = "ic-detay-kullaniciya-gitmemeli"


@pytest.fixture
def hatali(app):
    """Bilerek hata veren sayfalar eklenmiş uygulama."""
    def patla():
        raise RuntimeError(GIZLI_DETAY)

    def anahtarli():
        raise RuntimeError(f"istek reddedildi, anahtar={app.config['ANTHROPIC_API_KEY']}")

    def ayni_kullanici():
        for _ in range(2):
            db.session.add(User(username="ayni", password_hash="cok-gizli-ozet", role="customer"))
        db.session.commit()

    app.add_url_rule("/patla", view_func=patla, methods=["GET", "POST"])
    app.add_url_rule("/api/patla", "api_patla", view_func=patla)
    app.add_url_rule("/anahtarli", view_func=anahtarli)
    app.add_url_rule("/ayni", view_func=ayni_kullanici)
    app.add_url_rule("/yasak", "yasak", view_func=lambda: abort(403, description=GIZLI_DETAY))
    app.add_url_rule("/klasor/", "klasor", view_func=lambda: "tamam")
    return app


def test_beklenmeyen_hatada_sade_500_sayfasi(hatali):
    cevap = hatali.test_client().get("/patla")
    govde = cevap.get_data(as_text=True)
    assert cevap.status_code == 500
    assert "Beklenmeyen bir hata oluştu" in govde
    assert GIZLI_DETAY not in govde
    assert "Traceback" not in govde


def test_beklenmeyen_hatanin_ayrintisi_loga_yazilir(hatali, caplog):
    with caplog.at_level(logging.ERROR):
        hatali.test_client().get("/patla")
    assert "RuntimeError" in caplog.text
    assert GIZLI_DETAY in caplog.text
    assert "/patla" in caplog.text


def test_logda_istek_govdesi_ve_sorgu_dizesi_yok(hatali, caplog):
    with caplog.at_level(logging.DEBUG):
        hatali.test_client().post("/patla?token=sorgu-gizlisi",
                                  data={"password": "Parola123!", "message": "tam mesaj metni"})
    assert "sorgu-gizlisi" not in caplog.text
    assert "Parola123!" not in caplog.text
    assert "tam mesaj metni" not in caplog.text


def test_logda_api_anahtari_maskelenir(hatali, caplog):
    hatali.config["ANTHROPIC_API_KEY"] = "test-anahtari-0123456789"
    with caplog.at_level(logging.ERROR):
        hatali.test_client().get("/anahtarli")
    assert "test-anahtari-0123456789" not in caplog.text
    assert "[gizlendi]" in caplog.text


def test_logda_veritabani_parametreleri_yok(hatali, caplog):
    with caplog.at_level(logging.ERROR):
        cevap = hatali.test_client().get("/ayni")
    assert cevap.status_code == 500
    assert "IntegrityError" in caplog.text
    assert "cok-gizli-ozet" not in caplog.text


def test_gizle_anthropic_bicimindeki_anahtari_maskeler(app):
    assert gizle("x sk-ant-api03-AbC_123-xyz y") == "x [gizlendi] y"


def test_bulunamayan_sayfa_sade_404(client):
    cevap = client.get("/yok-boyle-bir-sayfa")
    assert cevap.status_code == 404
    assert "Sayfa bulunamadı" in cevap.get_data(as_text=True)


def test_abort_aciklamasi_kullaniciya_gosterilmez(hatali):
    cevap = hatali.test_client().get("/yasak")
    assert cevap.status_code == 403
    assert GIZLI_DETAY not in cevap.get_data(as_text=True)


@pytest.mark.parametrize("yol,kod", [("/api/yok", 404), ("/api/patla", 500)])
def test_api_hatalari_tek_bicimli_json(hatali, yol, kod):
    cevap = hatali.test_client().get(yol)
    assert cevap.status_code == kod
    veri = cevap.get_json()
    assert veri["ok"] is False
    assert veri["error"]["code"] == kod
    assert veri["error"]["message"]
    assert GIZLI_DETAY not in cevap.get_data(as_text=True)


def test_405_izin_verilen_yontemleri_korur(client):
    cevap = client.get("/logout")
    assert cevap.status_code == 405
    assert "POST" in cevap.headers["Allow"]


def test_yonlendirme_hata_sayilmaz(hatali):
    assert hatali.test_client().get("/klasor").status_code == 308


def test_csrf_hatasi_anlasilir_mesaj_verir():
    class CsrfAcik(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfAcik)
    cevap = app.test_client().post("/login", data={"username": "a", "password": "b"})
    assert cevap.status_code == 400
    assert "Sayfayı yenileyip tekrar deneyin" in cevap.get_data(as_text=True)


def test_debug_modunda_hata_ayiklayiciya_birakilir(hatali):
    hatali.debug = True
    with pytest.raises(RuntimeError):
        hatali.test_client().get("/patla")
