"""Tema testleri (SD-15): sıcak ve samimi arayüz teması.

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
    beklenen = {"--sd-bg": "#FBF5EC", "--sd-yuzey": "#FFFDF9", "--sd-metin": "#2B2017",
                "--sd-soluk": "#7B6A5B", "--sd-cizgi": "#EADCC8", "--sd-ana": "#C4532A",
                "--sd-ikinci": "#2F5D50", "--sd-hata": "#A8322A",
                "--bs-primary-rgb": "196, 83, 42", "--bs-danger": "#A8322A"}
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
    assert "--bs-btn-focus-shadow-rgb: 196, 83, 42" in blok.group(1)


def test_uyari_ve_subtle_renkleri_sicak_palete_baglandi():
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
    assert "#C4532A" in svg.upper() and "#0D6EFD" not in svg.upper()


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
