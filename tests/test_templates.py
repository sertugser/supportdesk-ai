"""Arayüz temeli testleri (SD-03/B): yerel Bootstrap, menü, hata sayfaları."""
import re

import pytest
from flask import g

from app.extensions import db
from app.models import Business, Conversation, Message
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
    konusma = Conversation(business_id=isletme.id, customer_id=musteri.id, title="Örnek konuşma")
    konusma.messages.append(Message(business_id=isletme.id, role="user", content="Merhaba"))
    db.session.add(konusma)
    db.session.commit()
    siparis = orders.create_order(business_id=isletme.id, customer_id=musteri.id,
                                  items=[{"description": "Kupa", "quantity": 1,
                                          "unit_price_kurus": 5000}])
    return {"siparis": siparis.id, "konusma": konusma.id}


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


def _yan_menu(html):
    """Sahip yan menüsünün (aside#yan-menu) içi."""
    return html.split('id="yan-menu"', 1)[1].split("</aside>", 1)[0]


def test_sahip_yan_menusunde_panel_baglantilari(app, veri):
    html = _giris(app, "sahip").get("/owner/orders").get_data(as_text=True)
    yan = _yan_menu(html)
    for yol in ("/owner/products", "/owner/orders", "/owner/pricing", "/owner/knowledge",
                "/owner/conversations", "/owner/conversations/unanswered",
                "/owner/conversations/feedback", "/owner/tickets", "/owner/agent", "/owner/eval",
                "/owner/embed", "/owner/api-keys", "/owner/settings"):
        assert f'href="{yol}"' in yan, yol
    # bulunulan sayfa menüde işaretli, yalnızca bir öğe
    assert re.search(r'active"\s+aria-current="page"\s+href="/owner/orders"', yan)
    assert yan.count('aria-current="page"') == 1
    assert 'aria-label="İşletme menüsü"' in html and "offcanvas-lg" in html
    assert 'data-bs-toggle="offcanvas"' in html and 'data-bs-target="#yan-menu"' in html
    assert "Çıkış" in yan and 'name="csrf_token"' in yan
    assert '<body class="panel">' in html
    # eski kalabalık üst menü yok
    assert "navbar-expand-xl" not in html and 'id="ana-menu"' not in html


def test_yan_menude_isletme_kutusu_ve_gruplar(app, veri):
    yan = _yan_menu(_giris(app, "sahip").get("/owner/products").get_data(as_text=True))
    assert 'class="logo-isaret" aria-hidden="true"' in yan
    assert "Örnek" in yan and "sahip" in yan
    assert "Mağaza" in yan and "Asistan" in yan
    for metin in ("Ürünler", "Siparişler", "Fiyat kuralları", "Bilgi ve SSS", "Konuşmalar",
                  "Cevaplanamayan sorular", "Beğenilmeyen cevaplar", "Destek kayıtları",
                  "Asistan ayarları", "Değerlendirme", "Sitene ekle"):
        assert metin in yan, metin
    # her bağlantının ikonu var, ekran okuyucudan gizli
    assert yan.count('<svg') >= 12 and 'aria-hidden="true" focusable="false"' in yan
    assert "👎" not in yan and "👍" not in yan


@pytest.mark.parametrize("yol, aktif", [
    ("/owner/conversations", "/owner/conversations"),
    ("/owner/conversations/{konusma}", "/owner/conversations"),
    ("/owner/conversations/unanswered", "/owner/conversations/unanswered"),
    ("/owner/conversations/feedback", "/owner/conversations/feedback"),
    ("/owner/agent", "/owner/agent"),
    ("/owner/eval", "/owner/eval"),
    ("/owner/embed", "/owner/embed"),
    ("/owner/api-keys", "/owner/api-keys"),
    ("/owner/tickets", "/owner/tickets"),
])
def test_yan_menude_yalnizca_bulunulan_oge_aktif(app, veri, yol, aktif):
    yol = yol.format(konusma=veri["konusma"])
    yan = _yan_menu(_giris(app, "sahip").get(yol).get_data(as_text=True))
    assert yan.count('aria-current="page"') == 1, yol
    assert re.search(rf'active"\s+aria-current="page"\s+href="{aktif}"', yan), yol


@pytest.mark.parametrize("ad, harf", [("istanbul baskı", "İ"), ("ışık atölyesi", "I"), ("Örnek", "Ö")])
def test_isletme_kutusu_harfi_turkce_buyuk_harf(app, ad, harf):
    sahip = create_user("sahip2", SIFRE, "owner")
    db.session.add(Business(owner=sahip, name=ad, slug="harf-denemesi"))
    db.session.commit()
    html = _giris(app, "sahip2").get("/owner/products").get_data(as_text=True)
    assert f'<span class="isletme-harf" aria-hidden="true">{harf}</span>' in html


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


def test_isletme_ayarlari_ana_gezinmede_degil_kullanici_menusunde(app):
    """Ayarlar yan menünün gezinme listesinde değil, alttaki kullanıcı menüsünde (yukarı açılır)."""
    sahip = create_user("menu_sahip", "Parola123!", "owner")
    db.session.add(Business(owner=sahip, name="Menü", slug="menu"))
    db.session.commit()
    istemci = app.test_client()
    istemci.post("/login", data={"username": "menu_sahip", "password": "Parola123!"})
    yan = _yan_menu(istemci.get("/owner/products").get_data(as_text=True))
    gezinme = yan.split('<nav aria-label="İşletme menüsü"', 1)[1].split("</nav>", 1)[0]
    assert 'href="/owner/settings"' not in gezinme
    kullanici = yan.split("</nav>", 1)[1]
    assert 'class="dropup' in kullanici and '<ul class="dropdown-menu' in kullanici
    menu = kullanici.split('<ul class="dropdown-menu', 1)[1]
    assert re.search(r'href="/owner/settings">[\s\S]{0,400}İşletme ayarları', menu)
    assert "Genel bakış" in gezinme and 'href="/me"' in gezinme and "Çıkış" in menu
    assert "menu_sahip" in kullanici and "İşletme" in kullanici


def _olumsuz_rozet(html):
    eslesme = re.search(r'title="Olumsuz oy">(\d+)<span class="visually-hidden"> olumsuz oy</span>', html)
    return int(eslesme.group(1)) if eslesme else 0


def test_begenilmeyen_cevap_sayisi_yalnizca_kendi_isletmesi(app, kullanicilar, giris):
    from app.models import Conversation, Feedback, Message

    b, ayse = kullanicilar["b"], kullanicilar["ayse"]
    konusma = Conversation(business_id=b.id, customer_id=ayse.id)
    db.session.add(konusma)
    db.session.commit()
    cevap = Message(business_id=b.id, conversation_id=konusma.id, role="assistant", content="Merhaba")
    db.session.add(cevap)
    db.session.commit()
    db.session.add(Feedback(business_id=b.id, message_id=cevap.id, customer_id=ayse.id, rating=-1))
    db.session.commit()

    html_a = giris("sahip_a").get("/owner/products").get_data(as_text=True)
    html_b = giris("sahip_b").get("/owner/products").get_data(as_text=True)
    assert _olumsuz_rozet(_yan_menu(html_a)) == 0 and 'title="Olumsuz oy"' not in html_a
    assert _olumsuz_rozet(_yan_menu(html_b)) == 1


def test_olumsuz_oy_sayisi_hata_verirse_sifir_ve_log(app, kullanicilar, giris, monkeypatch, caplog):
    from app.services import feedback

    def patla(**_):
        raise RuntimeError("sayim-hatasi")

    monkeypatch.setattr(feedback, "counts", patla)
    with caplog.at_level("ERROR"):
        cevap = giris("sahip_a").get("/owner/products")
    assert cevap.status_code == 200
    assert 'title="Olumsuz oy"' not in cevap.get_data(as_text=True)
    assert any("sayim-hatasi" in (k.exc_text or "") or "sayim-hatasi" in k.getMessage()
               for k in caplog.records)


def test_isletmesi_olmayan_sahipte_yan_menu_yok(app):
    create_user("yeni_sahip", "Parola123!", "owner")
    istemci = app.test_client()
    istemci.post("/login", data={"username": "yeni_sahip", "password": "Parola123!"})
    cevap = istemci.get("/owner/business/new")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 200
    assert 'id="yan-menu"' not in html and 'class="panel"' not in html
    assert "navbar-expand-lg" in html and "Çıkış" in html


def test_musteri_ve_ziyaretcide_ust_menu_aynen(app, veri):
    for html in (_giris(app, "musteri").get("/me").get_data(as_text=True),
                 app.test_client().get("/login").get_data(as_text=True)):
        assert 'id="yan-menu"' not in html and "offcanvas" not in html
        assert 'class="navbar ust-menu navbar-expand-lg border-bottom mb-4"' in html
        assert 'id="ana-menu"' in html


def test_sahip_girisliyken_hata_sayfalari(app, veri):
    istemci = _giris(app, "sahip")
    cevap = istemci.get("/owner/yok")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 404
    assert 'class="logo-isaret" aria-hidden="true"' in html and "/static/css/app.css" in html
    # sonraki sayfa yine yan menüyle çizilir
    assert 'id="yan-menu"' in istemci.get("/owner/products").get_data(as_text=True)


def test_ikon_makrosu_satir_ici_svg(app):
    ikon = app.jinja_env.get_template("_ikonlar.html").module.ikon
    for ad in ("urun", "siparis", "fiyat", "bilgi", "konusma", "soru", "begenmeme", "kayit",
               "asistan", "olcum", "ekle", "anahtar", "ayar", "cikis", "menu", "begeni"):
        svg = str(ikon(ad))
        assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>"), ad
        assert 'viewBox="0 0 24 24"' in svg and 'stroke="currentColor"' in svg, ad
        assert 'fill="none"' in svg and 'aria-hidden="true" focusable="false"' in svg, ad
        assert 'width="18" height="18"' in svg and ("<path" in svg or "<circle" in svg), ad
    assert 'width="24" height="24"' in str(ikon("menu", 24))
