"""Sohbet arayüzü (SD-08/A): sayfa ile API'nin bağlantısı ve istemci betiğinin güvenliği.

Tarayıcıdaki davranış (balonlar, yazıyor durumu, araç satırları, tekrar dene) Edge
headless ile elle doğrulandı; burada sayfanın betiğe verdiği sözleşme ve
betiğin güvenlik kuralları test edilir.
"""
import re
from pathlib import Path

import pytest
from flask import g

from app.extensions import db
from app.models import Business
from app.services.accounts import create_user

SIFRE = "Parola123!"
XSS = "<script>alert('xss')</script>"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip = create_user("sahip", SIFRE, "owner")
    create_user("ayse", SIFRE, "customer")
    db.session.add(Business(owner=sahip, name="PrintLab 3D", slug="printlab-3d"))
    db.session.commit()

    def sahte_ajan(isletme, musteri, konusma, mesaj):
        return f"Cevap: {XSS}", ["get_order_status"]

    app.extensions["run_agent"] = sahte_ajan


def _giris(app, ad="ayse"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


@pytest.fixture
def betik(client):
    cevap = client.get("/static/js/chat.js")
    kod = cevap.get_data(as_text=True)
    cevap.close()
    assert cevap.status_code == 200
    return kod


@pytest.mark.parametrize("adres", ["/b/printlab-3d", "/b/printlab-3d/embed"])
def test_sohbet_sayfalari_betigi_yukler(app, veri, adres):
    html = _giris(app).get(adres).get_data(as_text=True)
    assert '<script src="/static/js/chat.js"></script>' in html
    assert 'data-api="/api/b/printlab-3d/chat"' in html
    assert "data-sohbet-girdi" in html and "data-mesajlar" in html


def test_girissiz_gomulu_sayfada_betik_yok(app, veri):
    html = app.test_client().get("/b/printlab-3d/embed").get_data(as_text=True)
    assert "chat.js" not in html


def test_sayfadaki_csrf_belirteci_ile_api_cagrisi(app, veri):
    """chat.js'in yaptığını taklit eder: meta etiketindeki belirteç X-CSRFToken başlığında."""
    app.config["WTF_CSRF_ENABLED"] = True
    client = _giris_csrf(app)
    html = client.get("/b/printlab-3d").get_data(as_text=True)
    belirtec = re.search(r'<meta name="csrf-token" content="([^"]+)"', html).group(1)
    api = re.search(r'data-api="([^"]+)"', html).group(1)

    cevap = client.post(api, json={"message": "Siparişim nerede?"}, headers={"X-CSRFToken": belirtec})
    assert cevap.status_code == 200
    veri_ = cevap.get_json()["data"]
    assert veri_["tools_used"] == ["get_order_status"]
    assert isinstance(veri_["conversation_id"], int)

    devam = client.post(api, json={"message": "Teşekkürler", "conversation_id": veri_["conversation_id"]},
                        headers={"X-CSRFToken": belirtec})
    assert devam.get_json()["data"]["conversation_id"] == veri_["conversation_id"]

    assert client.post(api, json={"message": "belirteçsiz"}).status_code == 400


def _giris_csrf(app):
    client = app.test_client()
    html = client.get("/login").get_data(as_text=True)
    belirtec = re.search(r'name="csrf_token" type="hidden" value="([^"]+)"', html).group(1)
    cevap = client.post("/login", data={"username": "ayse", "password": SIFRE, "csrf_token": belirtec})
    assert cevap.status_code == 302
    return client


def test_cevap_sunucuda_html_olarak_cizilmez(app, veri):
    """Model cevabı yalnızca JSON'da döner; sayfa şablonuna hiç girmez."""
    client = _giris(app)
    cevap = client.post("/api/b/printlab-3d/chat", json={"message": "merhaba"})
    assert XSS in cevap.get_json()["data"]["answer"]  # ham metin; kaçışlamayı istemci textContent ile yapar
    assert XSS not in client.get("/b/printlab-3d").get_data(as_text=True)


def test_betik_innerhtml_kullanmaz_textcontent_kullanir(betik):
    assert "innerHTML" not in betik and "insertAdjacentHTML" not in betik
    assert "document.write" not in betik and "eval(" not in betik
    assert "textContent" in betik


def test_betik_csrf_basligini_meta_etiketinden_gonderir(betik):
    assert 'meta[name="csrf-token"]' in betik
    assert '"X-CSRFToken"' in betik
    assert 'credentials: "same-origin"' in betik


def test_betik_enter_ile_gonderir_shift_enter_yeni_satir(betik):
    assert 'olay.key === "Enter" && !olay.shiftKey' in betik


def test_betik_tum_araclar_icin_etiket_var(betik):
    from app.models import ALL_TOOLS
    for arac in ALL_TOOLS:
        assert f"{arac}:" in betik, arac


def test_betik_adimlari_metin_olarak_cizer(betik):
    assert "veri.data.steps" in betik and "arac-satiri" in betik and "arac-baslik" in betik
    # Müşteri kod adını, argümanı ve süreyi görmez (panelde görünür)
    for sinif in ("arac-adi\"", "arac-arg", "arac-sure"):
        assert sinif not in betik, sinif
    assert "outerHTML" not in betik


def test_betik_arac_etiketleri_sunucu_basliklariyla_ayni(betik):
    """Canlı satırın başlığı geçmiş sohbetteki (_tur_ekleri.html) ile aynı."""
    sablon = (Path(__file__).resolve().parents[1] / "app/templates/customer/_tur_ekleri.html").read_text(encoding="utf-8")
    etiketler = re.findall(r'"(\w+)": "([^"]+)"', sablon)
    assert len(etiketler) == 9  # 7 araç ve 2 onay adımı; boş eşleşmeyle sahte geçmeyi önler
    for arac, etiket in etiketler:
        assert f'{arac}: "{etiket}"' in betik, arac
    assert "ARAC_ROZETLERI" not in betik and "arac-rozetleri" not in betik


def test_betik_oy_grubunu_kartlarin_arkasina_ekler(betik):
    assert "data-kartlar" in betik and "tur-kartlari" in betik and "data-adimlar" in betik


def test_arayuz_betiklerinde_emoji_yok(client):
    for ad in ("chat.js", "widget.js"):
        cevap = client.get(f"/static/js/{ad}")
        kod = cevap.get_data(as_text=True)
        cevap.close()
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", kod), ad
        assert "createElementNS" in kod and "http://www.w3.org/2000/svg" in kod
        assert "innerHTML" not in kod


def test_sohbet_stilleri_yeni_gorunumde():
    css = (Path(__file__).resolve().parents[1] / "app/static/css/app.css").read_text(encoding="utf-8")
    assert ".arac-rozetleri" not in css
    assert not re.search("[\u2713\u2714]", css)  # kaynak işareti metin karakteri değil, CSS noktası
    assert re.search(r"\.mesaj-musteri\s*{[^}]*background:\s*var\(--sd-ana\)[^}]*color:\s*var\(--sd-koyu-yazi\)", css)
    assert re.search(r"\.arac-satiri\s*{[^}]*overflow-wrap:\s*anywhere", css)
    assert re.search(r"\.arac-satiri\s*{[^}]*var\(--sd-ikinci\)", css)
    assert re.search(r"\.arac-hata\s*{[^}]*var\(--sd-hata\)", css)


def test_betik_hata_ve_tekrar_dene_iceriyor(betik):
    assert "Tekrar dene" in betik and "Yazıyor" in betik


def test_widget_iki_ornek_sitede_ayni_tek_satir(app, veri):
    client = app.test_client()
    satirlar = []
    for slug in ("printlab-3d", "kagit-kosesi"):
        html = client.get(f"/demo/{slug}").get_data(as_text=True)
        satir = re.search(r'<script src="/static/js/widget.js" data-business="([^"]+)"[^>]*></script>', html)
        assert satir and satir.group(1) == slug
        satirlar.append(satir.group(0).replace(slug, "SLUG"))
    assert len({re.sub(r' data-color="[^"]*"', "", s) for s in satirlar}) == 1
