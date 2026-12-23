"""Müşteri akışı (SD-03/D): /b/<slug>, gömülebilir sohbet, örnek siteler, ana sayfa."""
import re
from datetime import datetime

import pytest
from flask import g

from app.extensions import db
from app.models import Business
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():  # testte uygulama bağlamı istekler arasında paylaşılır
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahipler = [create_user(ad, SIFRE, "owner") for ad in ("sahip_pl", "sahip_kk", "sahip_gizli")]
    create_user("ayse", SIFRE, "customer")
    db.session.add_all([
        Business(owner=sahipler[0], name="PrintLab 3D", slug="printlab-3d"),
        Business(owner=sahipler[1], name="Kağıt Köşesi", slug="kagit-kosesi"),
        Business(owner=sahipler[2], name="Gizli Atölye", slug="gizli-atolye"),
    ])
    db.session.commit()


def _giris(app, ad="ayse"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


# --- /b/<slug> ---

def test_sohbet_sayfasi_giris_ister(app, veri):
    cevap = app.test_client().get("/b/printlab-3d")
    assert cevap.status_code == 302
    assert "/login?next=%2Fb%2Fprintlab-3d" in cevap.headers["Location"]


def test_musteri_sohbet_sayfasini_gorur(app, veri):
    html = _giris(app).get("/b/printlab-3d").get_data(as_text=True)
    assert "PrintLab 3D" in html
    assert 'data-api="/api/b/printlab-3d/chat"' in html
    assert "data-sohbet-form" in html


def test_sahip_sayfayi_gorur_ama_sohbet_formu_yok(app, veri):
    html = _giris(app, "sahip_pl").get("/b/printlab-3d").get_data(as_text=True)
    assert "Sohbet müşteri hesaplarıyla kullanılır" in html
    assert "data-sohbet-form" not in html


def test_olmayan_isletme_404(app, veri):
    assert _giris(app).get("/b/boyle-bir-isletme-yok").status_code == 404


def test_isletme_adi_kacislanir(app, veri):
    isletme = db.session.query(Business).filter_by(slug="kagit-kosesi").one()
    isletme.name = "<script>alert(1)</script>"
    db.session.commit()
    html = _giris(app).get("/b/kagit-kosesi").get_data(as_text=True)
    assert "<script>alert(1)" not in html


# --- /b/<slug>/embed ---

def test_gomulu_sayfa_girissizken_giris_formu(app, veri):
    cevap = app.test_client().get("/b/printlab-3d/embed")
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 200
    assert 'method="post"' in html and 'name="password"' in html
    assert "navbar" not in html and "<footer" not in html


def test_gomulu_giris_csrf_ister(app, veri):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    assert 'name="csrf_token"' in client.get("/b/printlab-3d/embed").get_data(as_text=True)
    cevap = client.post("/b/printlab-3d/embed", data={"username": "ayse", "password": SIFRE})
    assert cevap.status_code == 400


def test_gomulu_sayfa_iframe_icinde_acilabilir(app, veri):
    cevap = app.test_client().get("/b/printlab-3d/embed")
    assert "X-Frame-Options" not in cevap.headers
    assert cevap.headers["Content-Security-Policy"] == "frame-ancestors *"


@pytest.mark.parametrize("adres", ["/b/printlab-3d", "/login", "/demo/printlab-3d", "/"])
def test_diger_sayfalar_iframe_icinde_acilmaz(app, veri, adres):
    cevap = _giris(app).get(adres) if adres.startswith("/b/") else app.test_client().get(adres)
    assert cevap.headers["X-Frame-Options"] == "DENY"


def test_gomulu_giris_basarili_sohbeti_acar(app, veri):
    client = app.test_client()
    cevap = client.post("/b/printlab-3d/embed", data={"username": "ayse", "password": SIFRE})
    assert cevap.status_code == 302
    assert cevap.headers["Location"].endswith("/b/printlab-3d/embed")
    html = client.get("/b/printlab-3d/embed").get_data(as_text=True)
    assert "data-sohbet-form" in html
    assert 'name="password"' not in html


@pytest.mark.parametrize("girisli", [False, True])
def test_gomulu_sayfa_escape_betigini_yukler(app, veri, girisli):
    client = app.test_client()
    if girisli:
        client.post("/b/printlab-3d/embed", data={"username": "ayse", "password": SIFRE})
    html = client.get("/b/printlab-3d/embed").get_data(as_text=True)
    assert ("data-sohbet-form" in html) is girisli
    assert html.count('<script src="/static/js/gomulu.js"></script>') == 1


def test_escape_iframe_icinden_site_penceresini_kapatir(client):
    """Odak iframe'deyken Escape siteye ulaşmaz: gomulu.js mesaj yollar, widget.js kapatır."""
    cevap = client.get("/static/js/gomulu.js")
    gomulu = cevap.get_data(as_text=True)
    cevap.close()
    assert cevap.status_code == 200
    assert 'olay.key !== "Escape"' in gomulu and "defaultPrevented" in gomulu
    assert 'window.parent.postMessage({ supportdesk: "kapat" }, "*")' in gomulu
    assert "window.parent === window" in gomulu  # iframe dışında hiçbir şey yapmaz
    widget = _dosya("app/static/js/widget.js")
    dinleyici = widget[widget.index('addEventListener("message"'):]
    dinleyici = dinleyici[:dinleyici.index("});")]
    # Yalnızca kendi iframe'inden ve SupportDesk kökeninden gelen mesaj kabul edilir
    assert "olay.source !== cerceve.contentWindow || olay.origin !== kok" in dinleyici
    assert 'veri.supportdesk !== "kapat"' in dinleyici
    assert "ac(false)" in dinleyici and "dugme.focus()" in dinleyici


def test_gomulu_giris_hatali_genel_mesaj(app, veri):
    client = app.test_client()
    cevap = client.post("/b/printlab-3d/embed", data={"username": "ayse", "password": "yanlis-sifre"})
    html = cevap.get_data(as_text=True)
    assert cevap.status_code == 200
    assert "Kullanıcı adı veya şifre hatalı." in html
    assert client.get("/b/printlab-3d").status_code == 302  # giriş yapılmadı


def test_gomulu_olmayan_isletme_404(app, veri):
    assert app.test_client().get("/b/yok-boyle/embed").status_code == 404


# --- örnek siteler ---

@pytest.mark.parametrize("slug,ad", [("printlab-3d", "PrintLab 3D"), ("kagit-kosesi", "Kağıt Köşesi")])
def test_ornek_site_etiketli_ve_dogru_isletmenin_dugmesi(app, veri, slug, ad):
    html = app.test_client().get(f"/demo/{slug}").get_data(as_text=True)
    assert "Örnek site" in html and "gerçek bir işletme değildir" in html
    assert ad in html
    betikler = re.findall(r'<script src="([^"]+)" data-business="([^"]+)"', html)
    assert betikler == [("/static/js/widget.js", slug)]


def test_iki_ornek_site_farkli_isletmeyi_acar(app, veri):
    client = app.test_client()
    pl = client.get("/demo/printlab-3d").get_data(as_text=True)
    kk = client.get("/demo/kagit-kosesi").get_data(as_text=True)
    assert 'data-business="printlab-3d"' in pl and 'data-business="kagit-kosesi"' not in pl
    assert 'data-business="kagit-kosesi"' in kk and 'data-business="printlab-3d"' not in kk


def test_bilinmeyen_ornek_site_404(client):
    assert client.get("/demo/gizli-atolye").status_code == 404


def test_veri_yoksa_ornek_site_uyari_verir(client):
    html = client.get("/demo/printlab-3d").get_data(as_text=True)
    assert "python scripts/seed.py --reset" in html


def _parlaklik(renk):
    kanallar = [int(renk.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    d = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in kanallar]
    return 0.2126 * d[0] + 0.7152 * d[1] + 0.0722 * d[2]


def _kontrast(a, b):
    acik, koyu = sorted((_parlaklik(a), _parlaklik(b)), reverse=True)
    return (acik + 0.05) / (koyu + 0.05)


def _govde_renkleri(html):
    """<body style="--vurgu: ...; --zemin: ..."> içindeki renk değişkenleri."""
    stil = re.search(r'<body class="ornek-site site-[a-z]+" style="([^"]+)"', html).group(1)
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", stil))


@pytest.mark.parametrize("slug,sinif", [("printlab-3d", "site-printlab"), ("kagit-kosesi", "site-kagit")])
def test_ornek_site_iskeleti_bolumler_ve_renk(app, veri, slug, sinif):
    html = app.test_client().get(f"/demo/{slug}").get_data(as_text=True)
    assert f'<body class="ornek-site {sinif}"' in html
    assert ("<strong>Örnek site:</strong> SupportDesk AI tanıtımı için hazırlanmıştır, "
            "gerçek bir işletme değildir.") in html
    for capa in ("hizmetler", "nasil", "sss", "iletisim"):
        assert f'id="{capa}"' in html and f'href="#{capa}"' in html, capa
    assert "#0d6efd" not in html.lower()
    # Sohbet düğmesinin rengi sitenin vurgusu: data-color = --vurgu
    renk = re.search(r'data-color="(#[0-9A-Fa-f]{6})"', html).group(1)
    assert _govde_renkleri(html)["vurgu"] == renk
    # Logo satır içi SVG; dış kaynak yok; tek betik widget
    assert re.search(r'class="site-marka"[^>]*>\s*<svg', html)
    assert not re.search(r'(src|href)="(https?:)?//', html)
    assert html.count("<script") == 1
    assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", html)  # arayüzde emoji yok


def test_printlab_kimligi_ve_icerigi(app, veri):
    html = app.test_client().get("/demo/printlab-3d").get_data(as_text=True)
    renkler = _govde_renkleri(html)
    assert renkler["vurgu"] == "#1D4A36"  # koyu yeşil
    assert 'data-color="#1D4A36"' in html
    # Hero: iki düğme; "Sohbetten sorun" sağ alttaki sohbet düğmesini anlatır (JS yok)
    assert ">Sohbetten sorun<" in html and 'href="#hizmetler"' in html
    assert "Sağ alttaki" in html
    # Nasıl çalışıyoruz: üç adım, dosya -> fiyat -> baskı/kargo
    adimlar = re.findall(r'<li class="adim">.*?<h3[^>]*>(.*?)</h3>', html, re.S)
    assert len(adimlar) == 3
    assert "Dosya" in adimlar[0] and "Fiyat" in adimlar[1] and "kargo" in adimlar[2].lower()
    # SSS açılır kapanır; mevcut içerik korunur
    assert html.count('<details class="sss-oge"') >= 3
    for metin in ("PLA", "PETG", "ABS", "STL, OBJ ve 3MF", "Sipariş kodunuzla",
                  "Hafta içi", "09:00-18:00", "Cumartesi", "10:00-14:00", "Örnek Mah. Atölye Sok. No: 3"):
        assert metin in html, metin


def test_printlab_renk_ciftleri_okunur(app, veri):
    r = _govde_renkleri(app.test_client().get("/demo/printlab-3d").get_data(as_text=True))
    ciftler = [("metin", "zemin"), ("metin", "yuzey"), ("soluk", "zemin"), ("soluk", "yuzey"),
               ("vurgu", "zemin"), ("vurgu", "yuzey"), ("vurgu", "vurgu-yumusak"),
               ("koyu-metin", "vurgu-koyu"), ("koyu-soluk", "vurgu-koyu"), ("isaret", "vurgu-koyu"),
               ("koyu-metin", "vurgu")]
    for on, arka in ciftler:
        assert _kontrast(r[on], r[arka]) >= 4.5, (on, arka)
    assert _kontrast("#FFFFFF", r["vurgu"]) >= 4.5  # sohbet düğmesinin beyaz simgesi


def test_kagit_kosesi_kimligi_ve_icerigi(app, veri):
    html = app.test_client().get("/demo/kagit-kosesi").get_data(as_text=True)
    assert _govde_renkleri(html)["vurgu"] == "#1F3A68"  # lacivert
    assert 'data-color="#1F3A68"' in html and "#198754" not in html
    # Hero görseli: çizgili defter sayfası ve yapışkan not (CSS ile, görsel dosyası yok)
    assert 'class="defter-sayfa"' in html and 'class="yapiskan-not"' in html
    # Nasıl çalışıyoruz: dosyayı getir/gönder -> aynı gün baskı -> teslim al
    adimlar = re.findall(r'<li class="adim">.*?<h3[^>]*>(.*?)</h3>', html, re.S)
    assert len(adimlar) == 3
    assert "Dosya" in adimlar[0] and "Aynı gün" in adimlar[1] and "Teslim" in adimlar[2]
    assert html.count('<details class="sss-oge"') >= 3
    # Mevcut içerik korunur; eklenenler demo verisinden (scripts/seed.py)
    for metin in ("Kırtasiye", "Toplu baskı", "Kartvizit", "Spiral cilt", "Sayfa başı fiyatlandırılır",
                  "14 gün", "Her gün", "08:30-20:00", "Örnek Cad. No: 12", "500 sayfaya kadar"):
        assert metin in html, metin
    # Uydurma fiyat yok: sayfadaki tutarlar yalnızca SSS kayıtlarındaki 35 TL (spiral cilt) ve 500 TL (kargo)
    assert set(re.findall(r"\d+ TL", html)) <= {"35 TL", "500 TL"}


def test_kagit_kosesi_defter_sayfasi_siparis_degil_hizmet_listesi(app, veri):
    from scripts.seed import KAGIT_KOSESI
    html = app.test_client().get("/demo/kagit-kosesi").get_data(as_text=True)
    defter = re.search(r'<figure class="defter-sayfa">(.*?)</figure>', html, re.S).group(1)
    # Sipariş durumu çağrıştırmaz: başlıkta "sipariş" yok, işaretli kutu ya da "bitti" durumu yok
    baslik = re.search(r'<p class="defter-baslik">(.*?)</p>', defter).group(1)
    assert "sipariş" not in baslik.lower()
    assert "bitti" not in defter and "checked" not in defter and "<input" not in defter
    # Her not demo verisindeki (SSS kayıtları, ürün açıklama ve birimleri) bir metnin parçası
    kaynak = " ".join([icerik for _, icerik in KAGIT_KOSESI["knowledge"]]
                      + [f"{aciklama} {birim}" for _, aciklama, _, birim in KAGIT_KOSESI["products"]])
    notlar = re.findall(r"<small>(.*?)</small>", defter)
    assert len(notlar) >= 4
    for not_ in notlar:
        assert not_ in kaynak, not_


def test_kagit_kosesi_renk_ciftleri_okunur(app, veri):
    r = _govde_renkleri(app.test_client().get("/demo/kagit-kosesi").get_data(as_text=True))
    ciftler = [("metin", "zemin"), ("metin", "yuzey"), ("soluk", "zemin"), ("soluk", "yuzey"),
               ("vurgu", "zemin"), ("vurgu", "yuzey"), ("vurgu", "vurgu-yumusak"), ("metin", "vurgu-yumusak"),
               ("koyu-metin", "vurgu-koyu"), ("koyu-soluk", "vurgu-koyu"), ("isaret", "vurgu-koyu"),
               ("koyu-metin", "vurgu"),
               ("metin", "isaret"), ("vurgu", "isaret")]  # sarı sekme etiketleri, fosforlu vurgu
    for on, arka in ciftler:
        assert _kontrast(r[on], r[arka]) >= 4.5, (on, arka)
    assert _kontrast("#FFFFFF", r["vurgu"]) >= 4.5  # sohbet düğmesinin beyaz simgesi
    # Sohbet düğmesinin halkası: lacivert bant/alt bilgide açık halka, açık kâğıt zeminde koyu kenar
    assert _kontrast("#FFFDF9", r["vurgu-koyu"]) >= 3 and _kontrast("#2B2017", r["zemin"]) >= 3


def test_widget_varsayilan_renk_kiremit_ve_dugme_halkali():
    from pathlib import Path
    kod = (Path(__file__).resolve().parents[1] / "app/static/js/widget.js").read_text(encoding="utf-8")
    assert "#0d6efd" not in kod.lower()
    assert 'getAttribute("data-color") || "#C4532A"' in kod
    # Düğme her sitede seçilsin: açık halka (koyu zeminde) + ince koyu dış kenar (açık zeminde) + gölge
    golge = re.search(r'boxShadow: "(0 0 0 3px #FFFDF9, 0 0 0 4\.5px #2B2017, [^"]+)"', kod)
    assert golge, "düğmede halka yok"
    assert _kontrast("#FFFDF9", "#12301F") >= 3 and _kontrast("#2B2017", "#F2EFE4") >= 3


def _dosya(yol):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / yol).read_text(encoding="utf-8")


@pytest.mark.parametrize("slug", ["printlab-3d", "kagit-kosesi"])
def test_hero_dugmesi_sohbeti_acar_js_yoksa_nota_gider(app, veri, slug):
    html = app.test_client().get(f"/demo/{slug}").get_data(as_text=True)
    dugme = re.search(r'<a [^>]*>Sohbetten sorun</a>', html).group(0)
    assert "data-sohbet-ac" in dugme and 'href="#sohbet-notu"' in dugme
    # Gömme satırı değişmez: tek betik, aynı biçim
    assert re.search(r'<script src="/static/js/widget.js" data-business="[a-z0-9-]+" data-color="#[0-9A-F]{6}"></script>', html)


def test_widget_data_sohbet_ac_tiklamasini_yakalar_ve_odak_halkasi_var():
    kod = _dosya("app/static/js/widget.js")
    # Belgeye tek, devredilmiş tıklama dinleyicisi: [data-sohbet-ac] -> paneli aç
    assert 'closest("[data-sohbet-ac]")' in kod
    assert "preventDefault()" in kod and "ac(true)" in kod
    assert "innerHTML" not in kod
    # Klavye odağı düğmenin kendi halkasında: açık + koyu çift halka büyür, dış çizgi stil sayfasından gelmez
    assert re.search(r'ODAK_GOLGE = "0 0 0 3px #FFFDF9, 0 0 0 4\.5px #2B2017, 0 0 0 7px #FFFDF9, 0 0 0 9\.5px #2B2017', kod)
    assert 'outline: "2px solid transparent"' in kod
    assert ':focus-visible' in kod


def test_ornek_site_css_duzeltmeleri():
    css = _dosya("app/static/css/app.css")
    ornek = css[css.index("/* Örnek işletme siteleri"):css.index("/* Ana sayfa hero")]
    # Not sabit menünün altında kalmasın; gövde bir ekran boyuna kilitlenmesin (yapışık menü sayfa boyunca)
    assert re.search(r"scroll-margin-top: 5rem", ornek) and "#sohbet-notu" in ornek
    assert "body.ornek-site { height: auto; min-height: 100%; }" in ornek
    # Dar ekranda hero sütunu içerikten geniş olmasın
    assert "grid-template-columns: minmax(0, 1fr)" in ornek
    # Odak halkası yalnızca sitenin kendi alanlarında (sohbet düğmesi kendi halkasını çizer)
    assert ".ornek-site :focus-visible" not in ornek
    # Süs işaretleri ekran okuyucuda okunmaz
    assert 'content: "+" / "";' in ornek and r'content: "\2212" / "";' in ornek
    assert 'content: counter(bolum, decimal-leading-zero) " / " / "";' in ornek
    # İskelet sınıfları sitenin kapsamında
    for secici in (".adimlar {", ".adim {", ".saatler {", ".sss-oge {", ".bolum-baslik {", ".site-alt {"):
        assert f"\n.ornek-site {secici}" in ornek, secici
        assert f"\n{secici}" not in ornek, secici
    # Önek özgüllüğü artırır: genel paragraf kuralları sınıflı paragrafları (.hizmet-kod, .adim-meta) ezmesin
    assert ".ornek-site .hizmet-karti :where(p) {" in ornek and ".ornek-site .adim :where(p) {" in ornek


def test_printlab_pazar_satiri_yok(app, veri):
    html = app.test_client().get("/demo/printlab-3d").get_data(as_text=True)
    assert "Pazar" not in html  # demo verisindeki çalışma saatlerinde pazar yok


def test_widget_betigi_sunuluyor_ve_innerhtml_yok(client):
    cevap = client.get("/static/js/widget.js")
    kod = cevap.get_data(as_text=True)
    cevap.close()
    assert cevap.status_code == 200
    assert "data-business" in kod and "/embed" in kod
    assert "innerHTML" not in kod
    assert "textContent" in kod


# --- ana sayfa ---

def test_ana_sayfa_ornek_siteleri_gosterir_isletme_listesi_yok(app, veri):
    html = app.test_client().get("/").get_data(as_text=True)
    assert 'href="/demo/printlab-3d"' in html and 'href="/demo/kagit-kosesi"' in html
    assert "Gizli Atölye" not in html and "gizli-atolye" not in html


def test_ana_sayfa_sahibi_panele_yonlendirir(app, veri):
    html = _giris(app, "sahip_pl").get("/").get_data(as_text=True)
    assert "İşletme panelime git" in html


def _olcum_ekle(bitis=None, **summary):
    from app.models import EvalRun
    ozet = {"cases": 40, "repeats": 3, "runs": 120, "passed": 103,
            "tool_accuracy": 0.983, "isolation_violations": 0}
    ozet.update(summary)
    db.session.add(EvalRun(model_name="ornek-model", prompt_version="v4", case_count=40,
                           repeats=3, summary=ozet, results=[], finished_at=bitis))
    db.session.commit()


def test_ana_sayfa_olcum_satiri_son_kayittan(app, veri):
    _olcum_ekle(passed=90, tool_accuracy=0.5)  # eski kayıt
    _olcum_ekle(bitis=datetime(2026, 12, 16, 14, 16, 54))
    html = app.test_client().get("/").get_data(as_text=True)
    assert "data-olcum" in html
    assert "Ölçüm (16.12.2026):" in html and "Son ölçüm" not in html
    assert "103/120 geçti" in html and "doğru araç %98" in html and "izolasyon ihlali 0" in html
    assert "ornek-model" in html
    assert "90/120" not in html


def test_ana_sayfa_olcum_tarihi_bitis_yoksa_olusturma_zamanindan(app, veri):
    from app.models import EvalRun
    _olcum_ekle()
    kayit = db.session.query(EvalRun).one()
    kayit.created_at = datetime(2026, 11, 3, 9, 0, 0)
    db.session.commit()
    html = app.test_client().get("/").get_data(as_text=True)
    assert "Ölçüm (03.11.2026):" in html


def test_ana_sayfa_olcum_tarihi_yoksa_yalniz_olcum(app, veri, monkeypatch):
    from types import SimpleNamespace
    from app.services import evaluations
    # created_at boş bırakılamaz (NOT NULL); iki tarih de yoksa durumu sahte kayıtla dene.
    sahte = SimpleNamespace(summary={"runs": 120, "passed": 103}, model_name="ornek-model",
                            finished_at=None, created_at=None)
    monkeypatch.setattr(evaluations, "latest_runs", lambda limit=2: [sahte])
    assert evaluations.home_summary()["date"] is None
    html = app.test_client().get("/").get_data(as_text=True)
    assert '<span class="olcum-etiket">Ölçüm:</span>' in html
    assert "Son ölçüm" not in html and "Ölçüm (" not in html


def test_ana_sayfa_olcum_eksik_parcalar_atlanir(app, veri):
    _olcum_ekle(runs=None, tool_accuracy=None, isolation_violations=None)
    html = app.test_client().get("/").get_data(as_text=True)
    assert "103/40 geçti" in html  # runs yoksa toplam senaryo sayısı
    assert "doğru araç" not in html and "izolasyon ihlali" not in html


def test_ana_sayfa_olcum_yoksa_satir_yok(app, veri):
    assert "data-olcum" not in app.test_client().get("/").get_data(as_text=True)


def test_ana_sayfa_gecen_sayisi_yoksa_satir_yok(app, veri):
    _olcum_ekle(passed=None)
    assert "data-olcum" not in app.test_client().get("/").get_data(as_text=True)


def test_ana_sayfa_hero_ve_ornek_sohbet(app, veri):
    html = app.test_client().get("/").get_data(as_text=True)
    assert "İşletmeler için yapay zekâ destek asistanı" in html
    assert "Müşteriniz sorar. Asistan <em>veriye bakar</em>, sonra cevaplar." in html
    assert "Örnek sohbet" in html
    ornek = html[html.index("ornek-sohbet"):html.index("nasil-calisir-baslik")]
    assert "PL-2612-0002 siparişim nerede?" in ornek
    assert 'class="arac-satiri"' in ornek and "get_order_status" not in ornek
    assert '<span class="arac-baslik">Sipariş sorgulandı</span>' in ornek
    assert "→ Kargoda · 450,00 TL" in ornek and "3 ms" not in ornek
    assert "Siparişiniz kargoya verildi, 1-3 iş günü içinde elinizde olur." in ornek
    assert 'class="kart kart-siparis"' in ornek
    assert '<li class="simdi" aria-current="step">Kargoda</li>' in ornek
    assert ornek.count('class="tamam"') == 2
    assert 'aria-hidden' not in ornek


def test_ana_sayfa_bolum_sirasi(app, veri):
    html = app.test_client().get("/").get_data(as_text=True)
    sira = [html.index(s) for s in ("hero-baslik", 'href="/demo/printlab-3d"',
                                     "nasil-calisir-baslik", "Uydurmaz, araç kullanır")]
    assert sira == sorted(sira)
