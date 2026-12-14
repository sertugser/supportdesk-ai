"""Dokümantasyon (SD-03/A): README ve docs içindeki göreli bağlantılar kırık olmasın."""
import re
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
BELGELER = [KOK / "README.md", *sorted((KOK / "docs").rglob("*.md"))]
_BAGLANTI = re.compile(r"\]\(([^)\s]+)\)")


@pytest.mark.parametrize("belge", BELGELER, ids=lambda p: str(p.relative_to(KOK)))
def test_goreli_baglantilar_var(belge):
    for hedef in _BAGLANTI.findall(belge.read_text(encoding="utf-8")):
        if re.match(r"^(https?:|mailto:|#)", hedef):
            continue
        yol = (belge.parent / hedef.split("#")[0]).resolve()
        assert yol.exists(), f"{belge.name}: kırık bağlantı {hedef}"


def test_karar_kayitlari_listede():
    liste = (KOK / "docs" / "decisions" / "README.md").read_text(encoding="utf-8")
    for karar in (KOK / "docs" / "decisions").glob("[0-9][0-9][0-9]-*.md"):
        if not karar.name.startswith("000-"):
            assert karar.name in liste, karar.name


def test_readme_ders_kurallari_ve_kurulum_basliklari():
    metin = (KOK / "README.md").read_text(encoding="utf-8")
    for baslik in ("## Hangi problemi çözüyor?", "## Ders kurallarına uyum", "## Teknolojiler",
                   "## Kurulum", "## Çalıştırma", "## Test", "## Mimari", "## Ekip"):
        assert baslik in metin, baslik
