"""Tema testleri (SD-15): yerel yazı tipleri."""
import re
from pathlib import Path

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
