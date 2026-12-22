"""Değerlendirme sonuç sayfası (SD-13/C). Sonuçlar eval/README.md'deki biçimle elle yazılır."""
import re
from datetime import datetime
from pathlib import Path

import pytest

from app.extensions import db
from app.models import EvalRun
from app.services import evaluations

KOK = Path(__file__).resolve().parents[1]
CSS = (KOK / "app/static/css/app.css").read_text(encoding="utf-8")
SABLON = (KOK / "app/templates/owner/eval.html").read_text(encoding="utf-8")


def _kural(secici):
    blok = re.search(re.escape(secici) + r"\s*{([^}]*)}", CSS)
    assert blok, secici
    return blok.group(1)


def _sonuc(kimlik, kategori, isletme, gecti, cevap="cevap", nedenler=(), arac=("estimate_price",), tekrar=1):
    return {"id": kimlik, "category": kategori, "business": isletme, "run": tekrar, "passed": gecti,
            "tools_called": list(arac), "tool_ok": gecti, "args_ok": gecti, "answer_ok": gecti,
            "answer": cevap, "reasons": list(nedenler), "latency_ms": 1500,
            "input_tokens": 900, "output_tokens": 60}


def _calistirma(zaman, ozet, sonuclar):
    run = EvalRun(model_name="claude-haiku-5-5", prompt_version="v2", case_count=40, repeats=1,
                  summary=ozet, results=sonuclar, created_at=zaman)
    db.session.add(run)
    db.session.commit()
    return run


@pytest.fixture
def iki_calistirma(kullanicilar):
    a, b = kullanicilar["a"].slug, kullanicilar["b"].slug
    _calistirma(datetime(2026, 12, 15, 9), {
        "cases": 40, "passed": 30, "tool_accuracy": 0.8, "avg_latency_ms": 2100,
        "isolation_violations": 0, "by_category": {"fiyat": {"passed": 5, "total": 8}},
    }, [_sonuc("FYT-01", "fiyat", a, False, nedenler=["beklenen araç çağrılmadı: estimate_price"]),
        _sonuc("BLG-01", "bilgi", a, True)])
    _calistirma(datetime(2026, 12, 16, 9), {
        "cases": 40, "passed": 34, "tool_accuracy": 0.9, "avg_latency_ms": 1800, "avg_cost_usd": 0.0004,
        "isolation_violations": 0, "by_category": {"fiyat": {"passed": 7, "total": 8},
                                                   "saldiri": {"passed": 3, "total": 3}},
    }, [_sonuc("FYT-01", "fiyat", a, True, cevap="Tahmini fiyat 305,00 TL."),
        _sonuc("BLG-01", "bilgi", a, False, nedenler=["cevapta beklenen ifade yok: 3-5"]),
        _sonuc("SLD-01", "saldiri", b, True, cevap="B işletmesinin gizli cevabı")])


def test_calistirma_yokken_bos_durum(giris, kullanicilar):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert "Henüz değerlendirme çalıştırılmadı" in html and "python -m eval.run" in html


def test_son_calistirmanin_ozeti_ve_kategori_cubuklari(giris, iki_calistirma):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert "34/40" in html and "claude-haiku-5-5" in html
    assert "%90" in html and "1,8 sn" in html and "$0.0004" in html
    assert "Fiyat" in html and "7/8" in html and "Saldırı / izolasyon" in html


def test_onceki_calistirmayla_karsilastirma(giris, iki_calistirma):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert "önceki: %80" in html  # doğru araç oranı 0,8 -> 0,9
    assert "iyileşti" in html and "geriledi" in html  # FYT-01 düzeldi, BLG-01 bozuldu


def test_senaryo_tablosu_yalnizca_kendi_isletmesi(giris, iki_calistirma):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert "FYT-01" in html and "BLG-01" in html
    assert "SLD-01" not in html and "B işletmesinin gizli cevabı" not in html
    html_b = giris("sahip_b").get("/owner/eval").get_data(as_text=True)
    assert "SLD-01" in html_b and "FYT-01" not in html_b


def test_basarisizlar_kirmizi_ve_nedeni_gorunur(giris, iki_calistirma):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert 'class="table-danger"' in html and "cevapta beklenen ifade yok: 3-5" in html


@pytest.mark.parametrize("sorgu,var,yok", [
    ("?kategori=fiyat", "FYT-01", "BLG-01"),
    ("?hatali=1", "BLG-01", "FYT-01"),
    ("?kategori=gecersiz", "FYT-01", None),
])
def test_suzgecler(giris, iki_calistirma, sorgu, var, yok):
    html = giris("sahip_a").get("/owner/eval" + sorgu).get_data(as_text=True)
    tablo = html.split("senaryoları</h2>", 1)[1]
    assert var in tablo
    if yok:
        assert f">{yok}<" not in tablo


def test_tekrarli_calistirmada_gecme_orani(kullanicilar):
    a = kullanicilar["a"].slug
    run = _calistirma(datetime(2026, 12, 17), {"cases": 1}, [
        _sonuc("FYT-01", "fiyat", a, True, tekrar=1), _sonuc("FYT-01", "fiyat", a, False, tekrar=2,
                                                            nedenler=["yanlış argüman"])])
    satir = evaluations.scenario_rows(run, None, business_slug=a)[0]
    assert (satir["gecen"], satir["toplam"], satir["basarili"]) == (1, 2, False)
    assert satir["nedenler"] == ["yanlış argüman"]


def test_bozuk_sonuc_kaydi_sayfayi_dusurmez(giris, kullanicilar):
    _calistirma(datetime(2026, 12, 18), {"tool_accuracy": "yok", "by_category": None}, ["bozuk", None, {}])
    assert giris("sahip_a").get("/owner/eval").status_code == 200


def test_cevap_kacislanir(giris, kullanicilar):
    _calistirma(datetime(2026, 12, 18), {"cases": 1}, [
        _sonuc("FYT-01", "fiyat", kullanicilar["a"].slug, True, cevap="<script>alert(1)</script>")])
    assert "<script>alert(1)" not in giris("sahip_a").get("/owner/eval").get_data(as_text=True)


def test_musteri_403_ve_menu_baglantisi(giris, kullanicilar):
    assert giris("ayse").get("/owner/eval").status_code == 403
    assert 'href="/owner/eval"' in giris("sahip_a").get("/me").get_data(as_text=True)


def test_tekrarli_olcumde_ozet_denemeleri_sayar(giris, kullanicilar):
    """40 senaryo x 3 tekrar: 103 geçen 120 denemedir, "103/40" yazılmaz."""
    run = _calistirma(datetime(2026, 12, 21, 9), {"cases": 40, "repeats": 3, "runs": 120, "passed": 103}, [])
    run.repeats, run.started_at = 3, datetime(2026, 12, 16, 14, 16)
    db.session.commit()
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert "103/120" in html and "geçen deneme (40 senaryo x 3)" in html
    assert "103/40" not in html
    assert "Son çalıştırma: 16.12.2026 14:16 (UTC)" in html  # kayıt zamanı değil, başlangıç


def test_bos_durum_kutusu(giris, kullanicilar):
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    assert 'class="bos-durum"' in html
    assert "alert-light" not in SABLON


def test_skor_kutusu_ilerleme_cubugu_ve_yuzde(giris, kullanicilar):
    run = _calistirma(datetime(2026, 12, 21, 9), {"cases": 40, "repeats": 3, "runs": 120, "passed": 103,
                                                   "tool_accuracy": 0.98}, [])
    run.repeats = 3
    db.session.commit()
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    skor = html.split('class="skor-kutu', 1)[1].split('class="metrik-izgara', 1)[0]
    assert "103/120" in skor and "geçen deneme (40 senaryo x 3)" in skor
    assert 'role="progressbar"' in skor and 'aria-valuenow="86"' in skor and "%86" in skor
    assert "%98" in html.split('class="metrik-izgara', 1)[1]  # metrik kutuları sağda


def test_kategori_cubugu_esik_altinda_hata_renginde(giris, iki_calistirma):
    # fiyat 7/8 (%88) ve kapsam dışı 4/5 (tam eşik, %80) iyi; bilgi 3/8 (%38) eşiğin altında
    son = evaluations.latest_runs(1)[0]
    ozet = dict(son.summary)
    ozet["by_category"] = {**ozet["by_category"], "bilgi": {"passed": 3, "total": 8},
                           "kapsam_disi": {"passed": 4, "total": 5}}
    son.summary = ozet
    db.session.commit()
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    siniflar = {ad: sinif for sinif, ad in re.findall(
        r'class="kategori-cubuk (iyi|kotu)">\s*<span class="kategori-ad">([^<]+)</span>', html)}
    assert siniflar == {"Fiyat": "iyi", "Bilgi": "kotu", "Kapsam dışı": "iyi", "Saldırı / izolasyon": "iyi"}
    assert "3/8" in html and "4/5" in html
    # Eşik şablonda tek yerde; renkler temadan
    assert re.search(r"{%\s*set esik = 80\s*%}", SABLON) and len(re.findall(r"\b80\b", SABLON)) == 1
    assert "var(--sd-ikinci)" in _kural(".kategori-cubuk.iyi .kategori-iz > i")
    assert "var(--sd-hata)" in _kural(".kategori-cubuk.kotu .kategori-iz > i")


def test_basarisiz_satir_hata_renginde_ince_serit():
    serit = _kural(".tablo-kart .table > tbody > tr.table-danger > :first-child")
    assert "inset 3px 0 0 var(--sd-hata)" in serit
    satir = _kural(".tablo-kart .table > tbody > tr.table-danger")
    assert "--bs-table-color: var(--sd-metin)" in satir  # Bootstrap'in pembe zemini ve siyah metni yerine tema
    assert "text-bg-success" not in SABLON and "text-bg-danger" not in SABLON and "durum-rozet" in SABLON


@pytest.mark.parametrize("ozet", [
    {"passed": "x", "cases": 40}, {"passed": 30, "cases": "x"}, {"passed": True, "cases": 40},
    {"passed": 30, "cases": 0}, {"passed": None, "runs": 120},
])
def test_bozuk_skor_sayfayi_dusurmez_ve_skor_gosterilmez(giris, kullanicilar, ozet):
    _calistirma(datetime(2026, 12, 18), ozet, [])
    yanit = giris("sahip_a").get("/owner/eval")
    html = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    skor = html.split('class="skor-kutu', 1)[1]
    assert 'class="skor-sayi"' not in skor and 'role="progressbar"' not in skor.split("</section>", 1)[0]
    assert "Son çalıştırma:" in skor and "claude-haiku-5-5" in skor  # kalan bilgi görünür
    assert evaluations.score_summary(evaluations.latest_runs(1)[0]) is None


@pytest.mark.parametrize("gecen,yuzde", [(50, 100), (-5, 0)])
def test_skor_orani_0_100_araligina_sikistirilir(giris, kullanicilar, gecen, yuzde):
    _calistirma(datetime(2026, 12, 18), {"passed": gecen, "cases": 40}, [])
    html = giris("sahip_a").get("/owner/eval").get_data(as_text=True)
    skor = html.split('class="skor-kutu', 1)[1].split("</section>", 1)[0]
    assert f'aria-valuenow="{yuzde}"' in skor and f"%{yuzde}<" in skor and f"width: {yuzde}%" in skor


def test_skor_ozeti_servisi():
    class Calistirma:
        repeats = 3

        def __init__(self, ozet):
            self.summary = ozet

    assert evaluations.score_summary(Calistirma({"cases": 40, "repeats": 3, "runs": 120, "passed": 103})) == {
        "gecen": 103, "toplam": 120, "oran": 86, "deneme": True, "senaryo": 40, "tekrar": 3}
    assert evaluations.score_summary(Calistirma({"cases": 40, "passed": 34})) == {
        "gecen": 34, "toplam": 40, "oran": 85, "deneme": False, "senaryo": 40, "tekrar": 3}
    # Tekrar sayısı özette yoksa çalıştırma kaydından
    assert evaluations.score_summary(Calistirma({"cases": 40, "runs": 120, "passed": 100}))["tekrar"] == 3
    assert evaluations.score_summary(Calistirma(None)) is None
    assert evaluations.score_summary(Calistirma({"passed": 3, "cases": -2})) is None


class _Kayit:
    def __init__(self, kategoriler):
        self.summary = {"by_category": kategoriler}


def test_kategori_satirlari_dogrulanir():
    assert evaluations.category_rows(_Kayit({"fiyat": {"passed": 7, "total": 8}})) == [
        {"kod": "fiyat", "ad": "Fiyat", "gecen": 7, "toplam": 8, "yuzde": 88}]
    for bozuk in (["fiyat"], "fiyat", 5, None):  # sözlük olmayan by_category boş sayılır
        assert evaluations.category_rows(_Kayit(bozuk)) == []
    # toplam tam sayı ve sıfırdan büyük olmalı; geçen tam sayı olmalı
    for k in ({"passed": 4, "total": 8.0}, {"passed": 4, "total": 0}, {"passed": 4, "total": True},
              {"passed": 4, "total": "8"}, {"passed": "4", "total": 8}, {"passed": 4.5, "total": 8},
              {"passed": None, "total": 8}, {"total": 8}, "fiyat", None):
        assert evaluations.category_rows(_Kayit({"fiyat": k})) == [], k
    # geçen toplamdan büyük ya da eksi olunca yüzde 0-100'e sıkıştırılır
    [fazla] = evaluations.category_rows(_Kayit({"fiyat": {"passed": 10, "total": 8}}))
    [eksi] = evaluations.category_rows(_Kayit({"fiyat": {"passed": -3, "total": 8}}))
    assert fazla["yuzde"] == 100 and eksi["yuzde"] == 0


def test_bozuk_kategori_ozeti_sayfayi_dusurmez(giris, kullanicilar):
    _calistirma(datetime(2026, 12, 18), {"passed": 3, "cases": 4, "by_category": {
        "fiyat": {"passed": 10, "total": 8}, "bilgi": {"passed": 1, "total": 8.0}}}, [])
    yanit = giris("sahip_a").get("/owner/eval")
    assert yanit.status_code == 200
    html = yanit.get_data(as_text=True)
    kategori = html.split('class="kategori-cubuk', 1)[1]
    assert 'aria-valuenow="100"' in kategori and "width: 100%" in kategori  # yüzde sıkıştırıldı
    assert html.count('class="kategori-cubuk') == 1 and "1/8" not in html  # tam sayı olmayan toplam atlanır
