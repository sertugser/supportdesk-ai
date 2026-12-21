"""Arayüz temeli testleri (SD-03/B): yerel Bootstrap, menü, hata sayfaları."""
import re
from pathlib import Path

import pytest
from flask import g

from app.extensions import db
from app.models import Business
from app.services import orders
from app.services.accounts import create_user

SIFRE = "Parola123!"
YEREL_DOSYALAR = {
    "/static/bootstrap/css/bootstrap.min.css",
    "/static/bootstrap/js/bootstrap.bundle.min.js",
    "/static/css/app.css",
}
_KAYNAK = re.compile(r'<(?:link|script)\b[^>]*\b(?:href|src)="([^"]+)"', re.I)
_STIL_YA_DA_BETIK = re.compile(r'<link\b[^>]*rel="stylesheet"[^>]*>|<script\b[^>]*\bsrc="[^"]*"', re.I)


@pytest.fixture
def veri(app):
    def temiz_baslat():  # testte uygulama bağlamı istekler arasında paylaşılır
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip = create_user("sahip", SIFRE, "owner")
    musteri = create_user("musteri", SIFRE, "customer")
    isletme = Business(owner=sahip, name="Örnek", slug="ornek")
    db.session.add(isletme)
    db.session.commit()
    siparis = orders.create_order(business_id=isletme.id, customer_id=musteri.id,
                                  items=[{"description": "Kupa", "quantity": 1,
                                          "unit_price_kurus": 5000}])
    return {"siparis": siparis.id}


def _giris(app, ad):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _harici_kaynaklar(html):
    """Sayfadaki stil ve betik dosyalarından izin verilen yerel dosyalar dışındakiler."""
    kaynaklar = []
    for etiket in _STIL_YA_DA_BETIK.findall(html):
        adres = _KAYNAK.search(etiket)
        if adres:
            kaynaklar.append(adres.group(1).split("?")[0])
    return [k for k in kaynaklar if k not in YEREL_DOSYALAR]


@pytest.mark.parametrize("dosya", sorted(YEREL_DOSYALAR))
def test_yerel_dosyalar_sunuluyor(client, dosya):
    cevap = client.get(dosya)
    assert cevap.status_code == 200
    assert len(cevap.data) > 100
    cevap.close()


def test_bootstrap_lisansi_repoda(client):
    cevap = client.get("/static/bootstrap/LICENSE")
    assert b"MIT License" in cevap.data
    cevap.close()


@pytest.mark.parametrize("adres", ["/login", "/register", "/olmayan-sayfa"])
def test_girissiz_sayfalarda_yalnizca_yerel_bootstrap(client, adres):
    html = client.get(adres).get_data(as_text=True)
    assert "/static/bootstrap/css/bootstrap.min.css" in html
    assert _harici_kaynaklar(html) == []
    assert 'name="viewport"' in html


def test_sahip_sayfalarinda_yalnizca_yerel_bootstrap(app, veri):
    client = _giris(app, "sahip")
    adresler = ["/me", "/owner/products", "/owner/products/new", "/owner/orders",
                "/owner/orders/new", f"/owner/orders/{veri['siparis']}", "/owner/settings"]
    for adres in adresler:
        cevap = client.get(adres)
        assert cevap.status_code == 200, adres
        html = cevap.get_data(as_text=True)
        assert "bootstrap.bundle.min.js" in html, adres
        assert _harici_kaynaklar(html) == [], adres


def test_sahip_menusunde_panel_baglantilari(app, veri):
    html = _giris(app, "sahip").get("/owner/orders").get_data(as_text=True)
    for baglanti in ('href="/owner/products"', 'href="/owner/orders"', 'href="/owner/settings"'):
        assert baglanti in html
    # bulunulan sayfa menüde işaretli
    assert re.search(r'nav-link active"\s+aria-current="page"\s+href="/owner/orders"', html)
    assert "Çıkış" in html


def test_musteri_menusunde_panel_yok(app, veri):
    html = _giris(app, "musteri").get("/me").get_data(as_text=True)
    assert 'href="/owner/products"' not in html
    assert "Müşteri" in html and "Çıkış" in html


def test_girissiz_menude_giris_ve_kayit(client):
    html = client.get("/login").get_data(as_text=True)
    assert 'href="/register"' in html and 'href="/login"' in html
    assert "Çıkış" not in html


def test_cikis_formu_csrf_alanli(app, veri):
    html = _giris(app, "musteri").get("/me").get_data(as_text=True)
    assert re.search(r'action="/logout"[\s\S]{0,200}name="csrf_token"', html)


def test_form_hatalari_alan_altinda(app):
    cevap = app.test_client().post("/register", data={"username": "x", "password": "1",
                                                      "password_confirm": "2", "role": "customer"})
    html = cevap.get_data(as_text=True)
    assert "is-invalid" in html and "invalid-feedback" in html


def test_403_sayfasi_bootstrap_ve_sade(app, veri):
    cevap = _giris(app, "musteri").get("/owner/products")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 403
    assert "403" in html and "Erişim yok" in html
    assert "/static/bootstrap/css/bootstrap.min.css" in html


def test_404_sayfasi(client):
    cevap = client.get("/yok/boyle/bir/sayfa")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 404
    assert "Sayfa bulunamadı" in html and 'href="/"' in html


def test_500_sayfasi_bootstrap_ve_ayrinti_yok(app):
    def patla():
        raise RuntimeError("ic-ayrinti")

    app.add_url_rule("/patla-sablon", view_func=patla)
    cevap = app.test_client().get("/patla-sablon")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 500
    assert "Bir şeyler ters gitti" in html and "ic-ayrinti" not in html
    assert "/static/bootstrap/css/bootstrap.min.css" in html


def test_flash_mesaji_kapatilabilir_uyari(app, veri):
    client = _giris(app, "musteri")
    html = client.post("/logout", follow_redirects=True).get_data(as_text=True)
    assert "alert-info" in html and "btn-close" in html


# --- SD-15/B: cila ve erişilebilirlik ---

def test_favicon_ve_icerige_gec_baglantisi(client):
    html = client.get("/login").get_data(as_text=True)
    assert 'rel="icon" type="image/svg+xml" href="/static/favicon.svg"' in html
    assert 'href="#icerik"' in html and 'id="icerik"' in html
    cevap = client.get("/static/favicon.svg")
    assert cevap.status_code == 200 and b"<svg" in cevap.data
    cevap.close()


def test_hata_sayfasinda_favicon(client):
    assert "/static/favicon.svg" in client.get("/yok").get_data(as_text=True)


def test_musteri_hesabim_kisayollari(app, veri):
    html = _giris(app, "musteri").get("/me").get_data(as_text=True)
    assert "Kısayollar" in html and 'href="/me/orders"' in html and 'href="/me/chats"' in html


def test_sahibin_hesabim_sayfasinda_musteri_kisayolu_yok(app, veri):
    assert "Kısayollar" not in _giris(app, "sahip").get("/me").get_data(as_text=True)


def test_siparis_formu_satirlari_etiketli(app, veri):
    html = _giris(app, "sahip").get("/owner/orders/new").get_data(as_text=True)
    assert 'aria-label="1. kalem ürünü"' in html and 'aria-label="5. kalem birim fiyatı"' in html


def test_isletme_menusu_kirilmaz_ve_ayarlar_kullanici_menusunde(app):
    """Sahip menüsü 9 öğe: 1200 pikselin altında açılır menü; ayarlar kullanıcı menüsünde."""
    sahip = create_user("menu_sahip", "Parola123!", "owner")
    db.session.add(Business(owner=sahip, name="Menü", slug="menu"))
    db.session.commit()
    istemci = app.test_client()
    istemci.post("/login", data={"username": "menu_sahip", "password": "Parola123!"})
    html = istemci.get("/owner/products").get_data(as_text=True)
    assert "navbar-expand-xl" in html
    menu, kullanici = html.split('<ul class="dropdown-menu', 1)
    assert 'href="/owner/settings"' not in menu.split('<ul class="navbar-nav me-auto">', 1)[1]
    assert 'href="/owner/settings">İşletme ayarları' in kullanici
    css = (Path(__file__).resolve().parents[1] / "app" / "static" / "css" / "app.css").read_text(encoding="utf-8")
    assert ".navbar-nav .nav-link { white-space: nowrap; }" in css
