"""Değerlendirme sonuç sayfası (SD-13/C). Sonuçlar eval/README.md'deki biçimle elle yazılır."""
from datetime import datetime

import pytest

from app.extensions import db
from app.models import EvalRun
from app.services import evaluations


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
