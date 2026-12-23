"""Tema testleri (SD-15): beyaz kâğıt, siyah mürekkep, tabela sarısı.

Kapsam: yerel yazı tipleri (dosyalar, lisanslar, @font-face ve url() hedefleri), --sd-* ve Bootstrap
değişken eşlemesi (:root), düğme/odak/bağlantı renkleri, uyarı ve *-subtle renkleri, logo ve favicon,
alt bilgi metni, giriş/kayıt kartı ve hata sayfası düzeni.
"""
import re
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
CSS = (KOK / "app/static/css/app.css").read_text(encoding="utf-8")
FONTLAR = KOK / "app/static/fonts"


def test_yazi_tipi_dosyalari_yerel_ve_woff2(client):
    dosyalar = sorted(FONTLAR.glob("*.woff2"))
    assert len(dosyalar) >= 6   # 3 aile x (latin + latin-ext), en az
    for d in dosyalar:
        cevap = client.get(f"/static/fonts/{d.name}")
        assert cevap.status_code == 200 and cevap.data[:4] == b"wOF2"
        cevap.close()


def test_yazi_tipi_lisanslari_repoda():
    for ad in ("OFL-Fraunces.txt", "OFL-DMSans.txt", "OFL-DMMono.txt"):
        assert "SIL OPEN FONT LICENSE" in (FONTLAR / ad).read_text(encoding="utf-8").upper()


def test_font_face_kurallari_yerel_ve_turkce_kapsiyor():
    bloklar = re.findall(r"@font-face\s*{[^}]*}", CSS)
    for aile in ("Fraunces", "DM Sans", "DM Mono"):
        aileninkiler = [b for b in bloklar if f'font-family: "{aile}"' in b]
        assert aileninkiler, aile
        # latin-ext alt kümesi (ı, ş, ğ, İ) her ailede var
        assert any("U+0100-02BA" in b or "U+0100-024F" in b for b in aileninkiler), aile
    assert "http" not in "".join(bloklar)          # dış adres yok
    assert all("url(../fonts/" in b for b in bloklar)


def _kok_degiskenleri():
    blok = re.search(r":root\s*{([^}]*)}", CSS).group(1)
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", blok))


def test_tema_renkleri_ve_bootstrap_eslesmesi():
    d = _kok_degiskenleri()
    beklenen = {"--sd-bg": "#FFFFFF", "--sd-yuzey": "#FFFFFF", "--sd-metin": "#17191B",
                "--sd-soluk": "#5B6266", "--sd-cizgi": "#D9DCDD", "--sd-ana": "#17191B",
                "--sd-sari": "#FFD02E", "--sd-fis": "#FFF3BF",
                "--sd-ikinci": "#1D6843", "--sd-hata": "#B3261E",
                "--bs-primary-rgb": "23, 25, 27", "--bs-danger": "#B3261E"}
    for ad, deger in beklenen.items():
        assert d.get(ad, "").strip().upper() == deger.upper(), ad
    for ad in ("--bs-body-bg", "--bs-body-color", "--bs-primary", "--bs-border-color",
               "--bs-body-font-family", "--bs-font-monospace", "--bs-link-color-rgb"):
        assert ad in d, ad


def test_font_face_url_hedefleri_diskte_var():
    adlar = re.findall(r"url\(\.\./fonts/([^)\s\"']+)\)", CSS)
    assert adlar
    for ad in adlar:
        assert (FONTLAR / ad).is_file(), ad


def test_btn_link_odak_halkasi_temada():
    blok = re.search(r"\.btn-link\s*{([^}]*)}", CSS)
    assert blok, ".btn-link kuralı yok"
    assert "--bs-btn-focus-shadow-rgb: 255, 208, 46" in blok.group(1)


def test_uyari_ve_subtle_renkleri_palete_baglandi():
    d = _kok_degiskenleri()
    assert d.get("--bs-danger-bg-subtle", "#f8d7da").strip().lower() != "#f8d7da"
    assert d.get("--bs-light-bg-subtle", "#fcfcfd").strip().lower() != "#fcfcfd"
    for renk in ("danger", "success", "info", "warning", "secondary", "light"):
        for parca in ("bg-subtle", "border-subtle", "text-emphasis"):
            assert f"--bs-{renk}-{parca}" in d, f"--bs-{renk}-{parca}"


def test_bootstrap_mavisi_kalmadi():
    assert "#0d6efd" not in CSS.lower() and "13, 110, 253" not in CSS


def test_dugmeler_ve_odak_halkasi_temada():
    assert re.search(r"\.btn-primary\s*{[^}]*--bs-btn-bg:\s*var\(--sd-ana\)", CSS)
    assert re.search(r":focus-visible\s*{[^}]*outline:[^}]*var\(--sd-ana\)", CSS)
    assert "--bs-form-invalid-color: var(--sd-hata)" in CSS


def test_logo_isareti_ust_menude_ve_favicon_temada(client):
    html = client.get("/login").get_data(as_text=True)
    assert 'class="logo-isaret" aria-hidden="true"' in html
    svg = (KOK / "app/static/favicon.svg").read_text(encoding="utf-8")
    assert "#FFD02E" in svg.upper() and "#0D6EFD" not in svg.upper()


def test_alt_bilgide_ders_projesi_metni_yok(client):
    html = client.get("/login").get_data(as_text=True)
    assert "SENG 461" not in html
    assert "çok işletmeli yapay zekâ destek asistanı" in html


def test_akis_kod_vurgusu_koyu_ana_renkte():
    assert re.search(r"\.akis-kod strong\s*{[^}]*var\(--sd-ana-koyu\)", CSS)


@pytest.mark.parametrize("adres", ["/login", "/register"])
def test_giris_kayit_karti_yeni_duzende(client, adres):
    html = client.get(adres).get_data(as_text=True)
    assert 'class="giris-kart' in html and "giris-baslik" in html
    assert 'class="logo-isaret" aria-hidden="true"' in html


def test_hata_sayfasi_temayi_ve_logoyu_aliyor(client):
    html = client.get("/yok/boyle").get_data(as_text=True)
    assert "/static/css/app.css" in html and 'class="logo-isaret"' in html
    assert 'class="btn btn-primary' in html
    # Marka metni ayrı bir öğede: flex boşluğu "SupportDesk" ile "AI" arasını açmasın.
    assert "<span>SupportDesk <em>AI</em></span>" in html


def _kural(secici):
    blok = re.search(re.escape(secici) + r"\s*{([^}]*)}", CSS)
    assert blok, secici
    return blok.group(1)


def test_yan_menu_genis_ekranda_sabit_ve_temada():
    # Geniş ekranda yan menü 260px, ekran boyunca yapışık; sağında krem çizgi.
    blok = re.search(r"@media \(min-width: 992px\)\s*{\s*\.yan-menu\s*{([^}]*)}", CSS)
    assert blok, "geniş ekran .yan-menu kuralı yok"
    for parca in ("position: sticky", "top: 0", "height: 100vh", "overflow-y: auto", "width: 260px",
                  "var(--sd-cizgi)"):
        assert parca in blok.group(1), parca


def test_yan_menu_aktif_oge_yumusak_zemin_koyu_metin():
    aktif = _kural(".yan-baglanti.active")
    assert "var(--sd-ana-yumusak)" in aktif and "var(--sd-ana-koyu)" in aktif
    assert "var(--sd-r-kucuk)" in _kural(".yan-baglanti")
    assert "text-transform: uppercase" in _kural(".yan-grup")


def test_panel_iki_sutun_ve_dar_ekranda_yuzey_zemin():
    assert "display: flex" in _kural(".panel-duzen")
    assert "max-width: 1200px" in _kural(".panel-icerik")
    assert "--bs-offcanvas-bg: var(--sd-yuzey)" in CSS


def test_yan_menu_dar_ekranda_kayar():
    # Dar ekranda offcanvas gövdesi ekran yüksekliğine küçülüp kaymalı: alttaki öğeler ve Çıkış erişilebilir.
    govde = _kural(".yan-menu .yan-menu-govde")
    assert "min-height: 0" in govde
    assert not re.search(r"flex:\s*1 0 auto|flex-shrink:\s*0", govde)
    # Büzülmeme yalnızca geniş ekranda (orada yan menünün kendisi kayar).
    genis = re.search(r"@media \(min-width: 992px\)\s*{\s*\.yan-menu\s*{[^}]*}\s*\.yan-menu \.yan-menu-govde\s*{([^}]*)}", CSS)
    assert genis and "flex: 1 0 auto" in genis.group(1)


# ---------- Panel sayfaları: durum rozetleri, tablolar, sayfa başlıkları ----------

ROZET_SINIFLARI = (".durum-preparing", ".durum-printing", ".durum-shipped", ".durum-delivered", ".durum-cancelled",
                   ".kayit-open", ".kayit-in_progress", ".kayit-closed",
                   ".oncelik-low", ".oncelik-normal", ".oncelik-high",
                   ".rozet-notr", ".rozet-yesil", ".rozet-uyari", ".rozet-hata")


def _kurallar(secici):
    """Seçici listesinde `secici` geçen (gruplu olanlar dahil) tüm kural gövdeleri."""
    return [govde for secler, govde in re.findall(r"([^{}]+){([^{}]*)}", CSS)
            if secici in [s.strip() for s in secler.split(",")]]


def _ozellik(govdeler, ad):
    for govde in reversed(govdeler):
        m = re.search(rf"(?:^|;|\s){ad}\s*:\s*([^;]+);", govde)
        if m:
            return m.group(1).strip()
    return None


def _hex(deger):
    d = _kok_degiskenleri()
    while deger and deger.startswith("var("):
        deger = d[re.match(r"var\((--[\w-]+)\)", deger).group(1)].strip()
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", deger or ""), deger
    return deger


def _kontrast(a, b):
    def parlaklik(h):
        kanallar = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        kanallar = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in kanallar]
        return 0.2126 * kanallar[0] + 0.7152 * kanallar[1] + 0.0722 * kanallar[2]
    x, y = sorted((parlaklik(a), parlaklik(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_durum_rozetleri_temada():
    durum = (KOK / "app/templates/_durum.html").read_text(encoding="utf-8")
    kayit = (KOK / "app/templates/owner/_kayit.html").read_text(encoding="utf-8")
    assert "text-bg-" not in durum and "durum-rozet" in durum
    assert "text-bg-" not in kayit and "durum-rozet" in kayit
    for kod in ("preparing", "printing", "shipped", "delivered", "cancelled"):
        assert f".durum-{kod}" in CSS


@pytest.mark.parametrize("secici", ROZET_SINIFLARI)
def test_rozet_renk_ciftleri_okunur(secici):
    # Her rozetin metin/zemin çifti en az 4.5:1; tanımsız özellik temel .durum-rozet kuralından gelir.
    govdeler = _kurallar(".durum-rozet") + _kurallar(secici)
    assert _kurallar(secici), secici
    zemin, metin = _ozellik(govdeler, "background"), _ozellik(govdeler, "color")
    assert _kontrast(_hex(zemin), _hex(metin)) >= 4.5, (secici, zemin, metin)


def test_rozet_makrolari_yeni_siniflarda(app):
    with app.test_request_context():
        durum = app.jinja_env.get_template("_durum.html").module
        kayit = app.jinja_env.get_template("owner/_kayit.html").module
        assert str(durum.durum_rozeti("printing", "Basılıyor")).strip() == \
            '<span class="durum-rozet durum-printing">Basılıyor</span>'
        assert 'class="durum-rozet durum-bilinmeyen"' in str(durum.durum_rozeti("bilinmeyen", "?"))
        assert 'class="durum-rozet kayit-in_progress">İşlemde<' in str(kayit.kayit_durumu("in_progress", "İşlemde"))
        assert 'class="durum-rozet oncelik-low">Düşük<' in str(kayit.oncelik("low", "Düşük"))


@pytest.fixture
def panel_verisi(app, kullanicilar):
    """İşletme A: bir ürün, basılan bir sipariş, işlemdeki bir destek kaydı."""
    from app.extensions import db
    from app.models import Conversation, Message, Product
    from app.services import orders, tickets

    a, ayse = kullanicilar["a"], kullanicilar["ayse"]
    urun = Product(business_id=a.id, name="Kupa", unit_price_kurus=5000)
    db.session.add(urun)
    db.session.commit()
    siparis = orders.create_order(business_id=a.id, customer_id=ayse.id,
                                  items=[{"product_id": urun.id, "quantity": 1}])
    orders.update_order_status(business_id=a.id, order_id=siparis.id, status="printing")
    konusma = Conversation(business_id=a.id, customer_id=ayse.id)
    konusma.messages.append(Message(role="user", content="Kupa kırık geldi"))
    db.session.add(konusma)
    db.session.commit()
    kayit, _ = tickets.open_or_update_ticket(business_id=a.id, customer_id=ayse.id, conversation_id=konusma.id,
                                             subject="Kırık kupa", summary="Kırık", priority="high")
    tickets.update_ticket(business_id=a.id, ticket_id=kayit.id, status="in_progress", owner_note="")
    return {"siparis": siparis.id, "kayit": kayit.id}


def test_panelde_camgobegi_ve_sari_rozet_yok(giris, panel_verisi):
    sahip = giris("sahip_a")
    sayfalar = {yol: sahip.get(yol).get_data(as_text=True) for yol in (
        "/owner/orders", f"/owner/orders/{panel_verisi['siparis']}", "/owner/tickets",
        f"/owner/tickets/{panel_verisi['kayit']}", "/owner/products", "/owner/pricing",
        "/owner/conversations", "/owner/conversations/unanswered")}
    for yol, html in sayfalar.items():
        assert "text-bg-info" not in html and "text-bg-warning" not in html, yol
    assert 'class="durum-rozet durum-printing"' in sayfalar["/owner/orders"]
    assert 'class="durum-rozet kayit-in_progress"' in sayfalar["/owner/tickets"]
    assert 'class="durum-rozet oncelik-high"' in sayfalar["/owner/tickets"]
    assert 'class="durum-rozet rozet-yesil">Aktif<' in sayfalar["/owner/products"]
    assert 'class="durum-rozet rozet-uyari ms-1">Destek kaydı<' in sayfalar["/owner/conversations"]
    musteri = giris("ayse").get("/me/orders").get_data(as_text=True)
    assert 'class="durum-rozet durum-printing"' in musteri


PANEL_BASLIKLARI = {
    "/owner/products": "Ürünler ve hizmetler", "/owner/orders": "Siparişler", "/owner/pricing": "Fiyat kuralları",
    "/owner/knowledge": "Bilgi ve SSS", "/owner/conversations": "Konuşmalar", "/owner/tickets": "Destek kayıtları",
    "/owner/conversations/unanswered": "Cevaplanamayan sorular",
    "/owner/conversations/feedback": "Beğenilmeyen cevaplar", "/owner/embed": "Sitene ekle",
    "/owner/agent": "Asistan ayarları"}


def test_panel_sayfa_basligi_ortak_duzende(giris, kullanicilar):
    sahip = giris("sahip_a")
    for yol, baslik in PANEL_BASLIKLARI.items():
        html = sahip.get(yol).get_data(as_text=True)
        assert re.search(r'<header class="sayfa-basligi">.*?<h1>\s*' + re.escape(baslik) + r"\s*</h1>", html, re.S), yol
    for parca in ("display: flex", "flex-wrap: wrap", "justify-content: space-between"):
        assert parca in _kural(".sayfa-basligi"), parca
    assert "var(--sd-soluk)" in _kural(".sayfa-basligi p")


def test_panel_tablolari_kart_icinde_ve_bos_durum_kutusu():
    kart = _kural(".tablo-kart")
    for parca in ("var(--sd-yuzey)", "var(--sd-cizgi)", "var(--sd-r)", "overflow"):
        assert parca in kart, parca
    baslik = _kural(".tablo-kart .table > thead th")
    assert "text-transform: uppercase" in baslik and "var(--sd-soluk)" in baslik
    assert "text-align: center" in _kural(".bos-durum")
    # Form sayfalarındaki düzenlenebilir kalem tabloları hariç: liste ve ayrıntı tabloları kart içinde.
    sablonlar = [y for y in (KOK / "app/templates/owner").glob("*.html") if not y.name.endswith("_form.html")] + [
        KOK / "app/templates/customer/orders.html", KOK / "app/templates/customer/order_detail.html"]
    for yol in sablonlar:
        metin = yol.read_text(encoding="utf-8")
        assert "table-responsive bg-body rounded border" not in metin, yol.name
        assert metin.count("<table") == metin.count('class="tablo-kart'), yol.name
    for ad in ("owner/products", "owner/orders", "owner/pricing", "owner/knowledge", "owner/conversations",
               "owner/tickets", "owner/unanswered", "owner/feedback", "owner/conversation_detail",
               "customer/orders"):
        metin = (KOK / f"app/templates/{ad}.html").read_text(encoding="utf-8")
        assert 'class="bos-durum"' in metin and "alert-light" not in metin, ad


def test_filtre_ve_sekme_cubuklari_dar_ekranda_alt_satira_kayar():
    assert "flex-wrap: wrap" in _kural(".filtre-cubugu")
    for ad in ("owner/orders", "owner/tickets", "owner/_konusma_sekmeleri"):
        metin = (KOK / f"app/templates/{ad}.html").read_text(encoding="utf-8")
        assert "filtre-cubugu" in metin and "flex-nowrap" not in metin, ad


def test_dar_ekranda_tablo_kaydirmasi_gorunur_ve_islemler_alt_alta():
    # Yatay kaydırma kalan tablolarda kenarda gölge belirir (yalnızca CSS, kaydırılacak içerik varken).
    golge = _kural(".tablo-kart > .table-responsive, .kaydirma-golgesi")
    assert "background-attachment: local, local, scroll, scroll" in golge
    assert "--bs-table-bg: transparent" in _kural(".tablo-kart > .table-responsive > .table, .kaydirma-golgesi > .table")
    dar = re.search(r"@media \(max-width: 575\.98px\)\s*{\s*\.tablo-kart \.table > :not\(caption\) > \* > \*\s*{([^}]*)}", CSS)
    assert dar and "padding" in dar.group(1)
    assert "flex-wrap: wrap" in _kural(".islem-dugmeleri")
    for ad in ("owner/products", "owner/pricing"):
        metin = (KOK / f"app/templates/{ad}.html").read_text(encoding="utf-8")
        assert '<div class="islem-dugmeleri">' in metin, ad
    for ad in ("owner/order_form", "owner/pricing_form"):
        assert "table-responsive kaydirma-golgesi" in (KOK / f"app/templates/{ad}.html").read_text(encoding="utf-8"), ad


def test_icerige_gec_baglantisi_odaklaninca_her_seyin_ustunde():
    # Yapışkan yan menü ve üst çubuk (z-index 1020) ile offcanvas (1045) bağlantının üstüne çıkmasın.
    for secici in (".visually-hidden-focusable:focus", ".visually-hidden-focusable:focus-within"):
        katman = _ozellik(_kurallar(secici), "z-index")
        assert katman and int(katman) > 1045, secici
