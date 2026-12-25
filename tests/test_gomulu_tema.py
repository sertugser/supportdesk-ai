"""Gömülü sohbet sitenin renginde açılır (?renk=RRGGBB); geçersiz renk yazılmaz."""
import pytest

from app.blueprints.customer import VARSAYILAN_MARKA, marka_rengi
from tests.conftest import TEST_SIFRESI


@pytest.mark.parametrize("deger, renk, yazi", [
    ("1D4A36", "#1D4A36", "#FFFFFF"),       # PrintLab koyu yeşil: beyaz yazı
    ("#1f3a68", "#1F3A68", "#FFFFFF"),      # başında # ve küçük harf de olur
    ("F4C842", "#F4C842", "#16181D"),       # açık sarı: koyu yazı
    ("FFFFFF", "#FFFFFF", "#16181D"),
])
def test_marka_rengi_gecerli(deger, renk, yazi):
    assert marka_rengi(deger) == {"renk": renk, "yazi": yazi, "ham": renk[1:]}


@pytest.mark.parametrize("deger", [None, "", "red", "1D4A3", "1D4A36A", "1D4A36;}", "#GGGGGG",
                                   "1D4A36\"><script>"])
def test_marka_rengi_gecersizse_varsayilan(deger):
    sonuc = marka_rengi(deger)
    assert sonuc["renk"] == "#" + VARSAYILAN_MARKA and sonuc["ham"] is None


def test_gomulu_sayfa_rengi_govdeye_yazar(app, kullanicilar):
    html = app.test_client().get("/b/isletme-a/embed?renk=1D4A36").get_data(as_text=True)
    assert 'style="--marka: #1D4A36; --marka-yazi: #FFFFFF;"' in html
    assert "/static/css/gomulu.css" in html
    assert "data-gomulu-kapat" in html          # giriş formunda da kapatma düğmesi


def test_gomulu_sayfa_gecersiz_rengi_yazmaz(app, kullanicilar):
    html = app.test_client().get('/b/isletme-a/embed?renk=1D4A36";x').get_data(as_text=True)
    assert "--marka: #" + VARSAYILAN_MARKA in html
    assert '";x' not in html


def test_gomulu_giris_rengi_korur(app, kullanicilar):
    client = app.test_client()
    client.get("/b/isletme-a/embed?renk=1D4A36")
    cevap = client.post("/b/isletme-a/embed?renk=1D4A36", data={"username": "ayse", "password": TEST_SIFRESI})
    assert cevap.status_code == 302
    assert cevap.headers["Location"].endswith("/b/isletme-a/embed?renk=1D4A36")


def test_girisli_gomulu_sohbette_avatar_kapat_ve_simgeli_gonder(kullanicilar, giris):
    html = giris("ayse").get("/b/isletme-a/embed?renk=1D4A36").get_data(as_text=True)
    assert 'class="gomulu-avatar"' in html and "data-gomulu-kapat" in html
    assert 'class="btn btn-primary gomulu-gonder" type="submit" aria-label="Gönder"' in html


def test_sohbet_sayfasi_gomulu_ogelerini_almaz(kullanicilar, giris):
    html = giris("ayse").get("/b/isletme-a").get_data(as_text=True)
    assert "gomulu-avatar" not in html and "data-gomulu-kapat" not in html
    assert '<button class="btn btn-primary" type="submit">Gönder</button>' in html


def test_widget_rengi_pencereye_gecirir():
    from pathlib import Path
    kod = (Path(__file__).resolve().parents[1] / "app/static/js/widget.js").read_text(encoding="utf-8")
    assert '"/embed" + "?renk=" + renk.slice(1)' in kod
    assert "/^#[0-9A-Fa-f]{6}$/" in kod
