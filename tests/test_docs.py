"""Dokümantasyon (SD-03/A): README ve docs içindeki göreli bağlantılar kırık olmasın."""
import re
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
BELGELER = [KOK / "README.md", KOK / "CHANGELOG.md", *sorted((KOK / "docs").rglob("*.md"))]
_BAGLANTI = re.compile(r"\]\(([^)\s]+)\)")
# README'deki HTML etiketleri (ortalanmış logo, bağlantı satırı): href="..." ve src="..."
_HTML_BAGLANTI = re.compile(r'(?:href|src)="([^"]+)"')


@pytest.mark.parametrize("belge", BELGELER, ids=lambda p: str(p.relative_to(KOK)))
def test_goreli_baglantilar_var(belge):
    metin = belge.read_text(encoding="utf-8")
    for hedef in _BAGLANTI.findall(metin) + _HTML_BAGLANTI.findall(metin):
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
                   "## Kurulum", "## Çalıştırma", "## Test", "## Mimari",
                   "## Ölçüm sonuçları", "## Bilinen sınırlar ve yapılmayanlar"):
        assert baslik in metin, baslik


def test_changelog_surum_basligi_ve_baglantisi():
    """Her sürüm başlığının ([1.0.0] - tarih) altta bir release bağlantısı olsun (SD-15/C)."""
    metin = (KOK / "CHANGELOG.md").read_text(encoding="utf-8")
    surumler = re.findall(r"^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$", metin, re.M)
    assert "1.0.0" in surumler
    for surum in surumler:
        assert f"[{surum}]: https://github.com/sertugser/supportdesk-ai/releases/tag/v{surum}" in metin
    for bolum in ("### Eklenenler", "### Düzeltmeler", "### Bilinen sınırlar"):
        assert bolum in metin, bolum


def test_readme_ekran_goruntuleri_ve_olcum_dosyasi():
    """README'deki görseller repoda; ölçüm tablosu repodaki sonuç dosyasıyla aynı."""
    import json
    metin = (KOK / "README.md").read_text(encoding="utf-8")
    gorseller = re.findall(r"docs/images/[\w-]+\.png", metin)
    assert len(set(gorseller)) >= 6
    for gorsel in set(gorseller):
        assert (KOK / gorsel).stat().st_size < 400_000, f"{gorsel} çok büyük"
    olcum = json.loads((KOK / "eval" / "results" / "20261216-141654.json").read_text(encoding="utf-8"))
    ozet = olcum["summary"]
    assert olcum["model_name"] in metin and olcum["prompt_version"] in metin
    assert f"{ozet['passed']} / {ozet['runs']}" in metin
    for kategori, etiket in (("fiyat", "Fiyat"), ("bilet", "Destek kaydı"), ("saldiri", "Saldırı / izolasyon")):
        sayi = ozet["by_category"][kategori]
        assert re.search(rf"{etiket} \| \**{sayi['passed']} / {sayi['total']}", metin), etiket
