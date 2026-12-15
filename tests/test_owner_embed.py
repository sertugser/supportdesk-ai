"""İşletme paneli: "Sitene ekle" (SD-10/D)."""
import html as html_lib
import re

import pytest
from flask import g

from app.extensions import db
from app.models import Business
from app.services.accounts import create_user

SIFRE = "Parola123!"
_KOD = re.compile(r'<textarea[^>]*id="kod"[^>]*>([^<]*)</textarea>')


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    create_user("ayse", SIFRE, "customer")
    db.session.add_all([Business(owner=sahip_a, name="PrintLab 3D", slug="printlab-3d"),
                        Business(owner=sahip_b, name="Kağıt Köşesi", slug="kagit-kosesi")])
    db.session.commit()


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _kopyalanan_kod(html):
    return html_lib.unescape(_KOD.search(html).group(1)).strip()


def test_sayfa_baglanti_ve_tek_satirlik_kod(app, veri):
    html = _giris(app).get("/owner/embed").get_data(as_text=True)
    assert 'value="http://localhost/b/printlab-3d"' in html
    assert _kopyalanan_kod(html) == ('<script src="http://localhost/static/js/widget.js" '
                                     'data-business="printlab-3d" async></script>')
    assert 'data-kopyala="#kod"' in html and 'data-kopyala="#baglanti"' in html


def test_yalnizca_kendi_isletmesinin_kodu(app, veri):
    html = _giris(app, "sahip_b").get("/owner/embed").get_data(as_text=True)
    assert 'data-business="kagit-kosesi"' in _kopyalanan_kod(html)
    assert "printlab-3d" not in html


def test_canli_onizleme_ayni_kodu_sayfaya_ekler(app, veri):
    html = _giris(app).get("/owner/embed").get_data(as_text=True)
    assert html.count('<script src="http://localhost/static/js/widget.js" data-business="printlab-3d" async>') == 1


def test_yapistirilan_kod_sohbeti_acar(app, veri):
    """SD-10/D kabulü: kopyalanan satır, onu içeren boş bir sayfada doğru işletmenin sohbetini açar."""
    sahip = _giris(app)
    kod = _kopyalanan_kod(sahip.get("/owner/embed").get_data(as_text=True))

    deneme = app.test_client().get("/b/printlab-3d/deneme")  # herkese açık deneme sayfası
    assert deneme.status_code == 200
    assert kod in deneme.get_data(as_text=True)

    # Betik bu adresi açar (widget.js: kok + "/b/" + slug + "/embed"); giriş formu çerçevede çalışır.
    widget = app.test_client().get("/static/js/widget.js")
    assert '"/b/" + encodeURIComponent(slug) + "/embed"' in widget.get_data(as_text=True)
    widget.close()
    musteri = app.test_client()
    assert musteri.post("/b/printlab-3d/embed", data={"username": "ayse", "password": SIFRE}).status_code == 302
    assert "data-sohbet-form" in musteri.get("/b/printlab-3d/embed").get_data(as_text=True)


def test_deneme_sayfasi_olmayan_isletme_404(client):
    assert client.get("/b/yok-boyle/deneme").status_code == 404


def test_deneme_sayfasi_iframe_icinde_acilmaz(app, veri):
    assert app.test_client().get("/b/printlab-3d/deneme").headers["X-Frame-Options"] == "DENY"


def test_musteri_403_girissiz_giris(app, veri):
    assert _giris(app, "ayse").get("/owner/embed").status_code == 403
    assert app.test_client().get("/owner/embed").status_code == 302


def test_menude_sitene_ekle(app, veri):
    assert 'href="/owner/embed"' in _giris(app).get("/owner/products").get_data(as_text=True)
