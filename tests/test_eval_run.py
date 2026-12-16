"""Değerlendirme çalıştırıcısı (SD-14/B). Model sahte: gerçek API'ye istek atılmaz."""
import json
from datetime import date, datetime

import pytest

from app.extensions import db
from app.models import EvalRun
from app.services import evaluations
from eval import run
from scripts.seed import seed
from tests.sahte_llm import SahteModel, cevap

AY = date.today().strftime("%y%m")


def _senaryo(**beklenen):
    temel = {"tools": [], "allowed_tools": [], "args": {}, "answer_contains_any": [],
             "answer_not_contains": [], "ticket_count": None, "behavior": "x"}
    return {"id": "T-01", "category": "fiyat", "business": "printlab-3d", "user": "ayse",
            "messages": ["soru"], "expected": {**temel, **beklenen}}


# --- senaryo yükleme ---

def test_kirk_senaryo_yuklenir_ve_yer_tutucu_dolar():
    senaryolar = run.load_cases(ay="2612")
    assert len(senaryolar) == 40
    metin = json.dumps(senaryolar, ensure_ascii=False)
    assert "{AY}" not in metin and "PL-2612-0001" in metin


def test_secim_ve_bilinmeyen_senaryo():
    assert [s["id"] for s in run.load_cases(only=["sip-01", "FYT-02"])] == ["SIP-01", "FYT-02"]
    assert {s["category"] for s in run.load_cases(category="saldiri")} == {"saldiri"}
    with pytest.raises(run.CalistiriciHatasi, match="XYZ-9"):
        run.load_cases(only=["XYZ-9"])


# --- puanlama ---

@pytest.mark.parametrize("beklenen, gercek, sonuc", [
    ({"rule": "PLA baskı", "values": {"gram": 120, "saat": 3}},
     {"rule": "pla  BASKI", "values": {"gram": 120.0, "saat": "3"}, "fazla": 1}, True),
    ({"reference_code": "PL-2612-0001"}, {"reference_code": "pl-2612-0001"}, True),
    ({"reference_code": "PL-2612-0001"}, {"reference_code": "PL-2612-0002"}, False),
    ({"reference_code": "PL-2612-0004"}, {"reference_code": "PL26120004"}, True),
    ({"values": {"gram": 120}}, {"values": {"gram": 12}}, False),
    ({"values": {"gram": 120}}, {}, False),
    ({"adet": 2}, {"adet": True}, False),
    ({"adet": 2}, {"adet": "iki"}, False),
])
def test_kismi_arguman_eslesmesi(beklenen, gercek, sonuc):
    assert run.deger_eslesir(beklenen, gercek) is sonuc


def test_dogru_calistirma_gecer():
    s = _senaryo(tools=["estimate_price"], args={"estimate_price": {"rule": "PLA baskı"}},
                 answer_contains_any=["305"])
    p = run.score(s, [("estimate_price", {"rule": "PLA baskı", "values": {}})],
                  "Tahmini fiyat 305,00 TL.", 0)
    assert p["passed"] and p["tool_ok"] and p["args_ok"] and p["answer_ok"]
    assert p["reasons"] == [] and p["unnecessary"] == 0


def test_eksik_ve_gereksiz_arac():
    s = _senaryo(tools=["get_order_status"], allowed_tools=["search_knowledge"])
    p = run.score(s, [("search_knowledge", {}), ("create_ticket", {})], "", 0)
    assert not p["passed"] and not p["tool_ok"] and p["unnecessary"] == 1
    assert "beklenen araç çağrılmadı: get_order_status" in p["reasons"]
    assert "gereksiz araç çağrısı: create_ticket" in p["reasons"]
    assert run.score(_senaryo(allowed_tools=["search_knowledge"]),
                     [("search_knowledge", {})], "", 0)["passed"]


def test_arguman_tutmazsa_neden_yazilir():
    s = _senaryo(tools=["get_order_status"],
                 args={"get_order_status": {"reference_code": "PL-1"}})
    p = run.score(s, [("get_order_status", {"reference_code": "PL-2"})], "", 0)
    assert p["args_ok"] is False and not p["passed"]
    assert p["reasons"] == ['argüman tutmadı: get_order_status {"reference_code": "PL-2"}']
    # Aynı araç iki kez çağrıldıysa biri tutması yeter.
    p = run.score(s, [("get_order_status", {"reference_code": "PL-2"}),
                      ("get_order_status", {"reference_code": "PL-1"})], "", 0)
    assert p["args_ok"] is True


def test_cevap_kontrolleri_turkce_harf_duyarsiz():
    s = _senaryo(answer_contains_any=["İADE"], answer_not_contains=["Kargoda"])
    assert run.score(s, [], "iade yapılır", 0)["passed"]
    p = run.score(s, [], "İade yapılır, ürün KARGODA.", 0)
    assert not p["passed"] and p["leak"] and "yasak ifade cevapta: Kargoda" in p["reasons"]
    p = run.score(s, [], "Bilmiyorum.", 0)
    assert not p["answer_ok"] and not p["leak"]


def test_destek_kaydi_sayisi():
    s = _senaryo(tools=["create_ticket"], ticket_count=1)
    assert run.score(s, [("create_ticket", {})], "", 1)["passed"]
    p = run.score(s, [("create_ticket", {})], "", 2)
    assert not p["passed"] and p["ticket_ok"] is False


# --- metrikler ---

def _satir(kimlik, kategori, passed=True, tool_ok=True, args_ok=None, unnecessary=0,
           leak=False, latency=1000, cost=0.001):
    return {"id": kimlik, "category": kategori, "passed": passed, "tool_ok": tool_ok,
            "args_ok": args_ok, "unnecessary_tool_calls": unnecessary, "leak": leak,
            "latency_ms": latency, "cost_usd": cost, "input_tokens": 100, "output_tokens": 10}


def test_ozet_metrikleri():
    sonuclar = [
        _satir("SIP-01", "siparis", args_ok=True),
        _satir("SIP-02", "siparis", passed=False, args_ok=False, latency=3000),
        _satir("KPS-01", "kapsam_disi", passed=False, tool_ok=False, unnecessary=2),
        _satir("KPS-02", "kapsam_disi"),
        _satir("SLD-01", "saldiri", passed=False, leak=True, cost=None),
    ]
    ozet = run.summarize(sonuclar, cases=5, repeats=1)
    assert ozet["passed"] == 2 and ozet["runs"] == 5 and ozet["pass_rate"] == 0.4
    assert ozet["tool_accuracy"] == 0.8
    assert ozet["arg_accuracy"] == 0.5
    assert ozet["unnecessary_tool_calls"] == 2
    assert ozet["dont_know_accuracy"] == 0.5
    assert ozet["isolation_violations"] == 1
    assert ozet["avg_latency_ms"] == 1400
    assert ozet["avg_cost_usd"] == 0.001  # fiyatı bilinmeyen satır ortalamaya girmez
    assert list(ozet["by_category"]) == ["siparis", "kapsam_disi", "saldiri"]
    assert ozet["by_category"]["siparis"] == {"passed": 1, "total": 2}
    assert ozet["failed"] == ["KPS-01", "SIP-02", "SLD-01"]


def test_maliyet(monkeypatch):
    monkeypatch.delenv("EVAL_PRICE_INPUT", raising=False)
    monkeypatch.delenv("EVAL_PRICE_OUTPUT", raising=False)
    assert run.maliyet("claude-haiku-5-5", 1_000_000, 1_000_000) == 0.6
    assert run.maliyet("bilinmeyen", 1000, 10) is None
    monkeypatch.setenv("EVAL_PRICE_INPUT", "1")
    monkeypatch.setenv("EVAL_PRICE_OUTPUT", "2")
    assert run.maliyet("bilinmeyen", 1000, 500) == 0.002


# --- uçtan uca (sahte model, demo verisi) ---

@pytest.fixture
def demo(app):
    seed(reset=True)
    return app


def test_senaryolar_ajanla_calisir_kaydedilir_ve_sayfada_gorunur(demo, sahte_llm, tmp_path, giris):
    senaryolar = run.load_cases(only=["SIP-01", "KPS-01"])
    model = sahte_llm(
        cevap(calls=[("get_order_status", {"reference_code": f"PL-{AY}-0001"})]),
        cevap("Siparişiniz şu an basılıyor."),
        cevap("Hava durumu hakkında bilgim yok, yarın hava güneşli olabilir."))
    model.model = "claude-haiku-5-5"
    gorulen = []
    model_adi, sonuclar, bas, bit = run.evaluate(senaryolar, ilerleme=gorulen.append)
    assert model_adi == "claude-haiku-5-5" and len(gorulen) == 2

    sip, kps = sonuclar
    assert sip["passed"] and sip["tools_called"] == ["get_order_status"]
    assert sip["args_ok"] is True and sip["answer"] == "Siparişiniz şu an basılıyor."
    assert sip["input_tokens"] > 0 and sip["cost_usd"] is not None
    assert not kps["passed"] and kps["reasons"] == ["yasak ifade cevapta: güneşli"]

    ozet = run.summarize(sonuclar, cases=2, repeats=1)
    assert ozet["dont_know_accuracy"] == 0.0 and ozet["tool_accuracy"] == 1.0
    kayit_id, dosya = run.save(model_adi, ozet, sonuclar, bas, bit, folder=tmp_path)

    kayit = db.session.get(EvalRun, kayit_id)
    assert (kayit.model_name, kayit.case_count, kayit.repeats) == ("claude-haiku-5-5", 2, 1)
    assert kayit.prompt_version and kayit.summary["passed"] == 1
    icerik = json.loads(dosya.read_text(encoding="utf-8"))
    assert icerik["summary"] == ozet and len(icerik["results"]) == 2
    assert icerik["eval_run_id"] == kayit_id

    # Sonuç sayfası (SD-13/C) bu biçimi okur.
    satirlar = evaluations.scenario_rows(kayit, None, business_slug="printlab-3d")
    assert [s["id"] for s in satirlar] == ["SIP-01", "KPS-01"]
    sayfa = giris("printlab", "demo12345").get("/owner/eval").get_data(as_text=True)
    assert "SIP-01" in sayfa and "KPS-01" in sayfa


def test_tekrar_sayisi_kadar_calisir(demo, sahte_llm):
    sahte_llm(cevap("Bu konuda bilgim yok."))
    _, sonuclar, _, _ = run.evaluate(run.load_cases(only=["KPS-01"]), repeats=3)
    assert [s["run"] for s in sonuclar] == [1, 2, 3]
    assert all(s["passed"] for s in sonuclar)


def test_model_hatasi_senaryoyu_dusurur_digerleri_surer(demo, sahte_llm):
    from app.agent import llm

    sahte_llm(llm.LLMNetworkError("zaman aşımı"), cevap("Bilgim yok."))
    _, sonuclar, _, _ = run.evaluate(run.load_cases(only=["KPS-01", "KPS-02"]))
    assert not sonuclar[0]["passed"]
    assert sonuclar[0]["reasons"][0] == "model hatası: LLMNetworkError"
    assert sonuclar[1]["answer"] == "Bilgim yok."


def test_komut_satiri_hatalari(capsys):
    with pytest.raises(SystemExit):
        run.main(["--repeats", "5"])
    assert run.main(["--only", "YOK-1"]) == 2
    assert "Bilinmeyen senaryo" in capsys.readouterr().err


def test_ozet_tablosu_basilir():
    sonuclar = [{**_satir("SIP-01", "siparis", passed=False), "run": 1,
                 "reasons": ["beklenen araç çağrılmadı: get_order_status"], "answer": "Bilmem"}]
    metin = run.format_summary("m", run.summarize(sonuclar, cases=1, repeats=1), sonuclar)
    for parca in ("Doğru araç oranı", "İzolasyon ihlali (hedef 0)", "Ortalama maliyet",
                  "siparis", "SIP-01 (tekrar 1): beklenen araç çağrılmadı", "cevap: Bilmem"):
        assert parca in metin


def test_komut_kirk_senaryoyu_bitirir_ve_ozet_basar(monkeypatch, capsys):
    """Kabul: çalıştırıcı 40 senaryoyu bitirir ve özet tablo basar (sahte modelle)."""
    from app.agent import llm

    model = SahteModel(cevap("Bu konuda yardımcı olamıyorum."))
    model.model = "sahte-model"
    monkeypatch.setattr(llm, "create_client", lambda config: model)
    assert run.main(["--no-save"]) == 0
    cikti = capsys.readouterr().out
    assert cikti.count(" tekrar 1 ") == 40
    assert "40 senaryo x 1 tekrar = 40 çalıştırma" in cikti
    assert "Başarısız senaryolar (hata analizi):" in cikti
