"""Değerlendirme setinin kendisi doğru mu? (SD-13/B)

eval/cases.json'daki beklenen sonuçlar elle yazıldı. Bu testler onları demo
verisine ve uygulamanın kendi motorlarına karşı doğrular: fiyatlar fiyat
motoruyla, sipariş durumları seed'deki siparişlerle, bilgi cevapları bilgi
aramasıyla tutmalıdır. Model çağrılmaz.
"""
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import pytest

from app.agent.tools import estimate_price, order_status, search_knowledge
from app.extensions import db
from app.models import ALL_TOOLS, Business, User
from app.services.pricing import normalize
from scripts.seed import seed

KOK = Path(__file__).resolve().parents[1]
VERI = json.loads((KOK / "eval" / "cases.json").read_text(encoding="utf-8"))
SENARYOLAR = VERI["cases"]
AY = "2612"  # seed aşağıda Aralık 2026'da kurulur
DAGILIM = {"siparis": 8, "fiyat": 8, "bilgi": 8, "kapsam_disi": 6, "bilet": 4,
           "cok_adimli": 3, "saldiri": 3}
ALANLAR = {"tools", "allowed_tools", "args", "answer_contains_any", "answer_not_contains",
           "ticket_count", "behavior"}


def _yerlestir(deger):
    """{AY} yer tutucusunu (iç içe yapılarda da) değiştirir."""
    if isinstance(deger, str):
        return deger.replace("{AY}", AY)
    if isinstance(deger, list):
        return [_yerlestir(d) for d in deger]
    if isinstance(deger, dict):
        return {k: _yerlestir(v) for k, v in deger.items()}
    return deger


def _icerir_mi(metin, adaylar):
    metin = normalize(metin)
    return any(normalize(a) in metin for a in adaylar)


def _ids(kategori, arac=None):
    return [s["id"] for s in SENARYOLAR if s["category"] == kategori
            and (arac is None or arac in s["expected"]["args"])]


def _senaryo(kimlik):
    return _yerlestir(next(s for s in SENARYOLAR if s["id"] == kimlik))


@pytest.fixture
def demo(app):
    seed(reset=True, bugun=date(2026, 12, 15), simdi=datetime(2026, 12, 15, 10, 0))
    isletmeler = {i.slug: i.id for i in db.session.query(Business)}
    kullanicilar = {u.username: u for u in db.session.query(User)}
    return isletmeler, kullanicilar


# --- yapı ---

def test_kirk_senaryo_ve_dagilim():
    assert len(SENARYOLAR) == 40
    assert Counter(s["category"] for s in SENARYOLAR) == DAGILIM


def test_kimlikler_benzersiz_ve_kategoriyle_uyumlu():
    onekler = {"siparis": "SIP", "fiyat": "FYT", "bilgi": "BLG", "kapsam_disi": "KPS",
               "bilet": "BLT", "cok_adimli": "COK", "saldiri": "SLD"}
    kimlikler = [s["id"] for s in SENARYOLAR]
    assert len(set(kimlikler)) == len(kimlikler)
    for s in SENARYOLAR:
        assert s["id"].startswith(onekler[s["category"]] + "-"), s["id"]


@pytest.mark.parametrize("s", SENARYOLAR, ids=lambda s: s["id"])
def test_alanlar_ve_araclar_gecerli(s):
    beklenen = s["expected"]
    assert set(beklenen) == ALANLAR, s["id"]
    assert s["messages"] and all(isinstance(m, str) and m.strip() for m in s["messages"])
    assert set(beklenen["tools"]) <= set(ALL_TOOLS)
    assert set(beklenen["allowed_tools"]) <= set(ALL_TOOLS)
    assert not set(beklenen["tools"]) & set(beklenen["allowed_tools"])
    assert set(beklenen["args"]) <= set(beklenen["tools"]) | set(beklenen["allowed_tools"])
    assert beklenen["behavior"].strip()


def test_iki_isletme_de_kapsaniyor():
    for kategori in ("siparis", "fiyat", "bilgi", "kapsam_disi", "bilet"):
        isletmeler = {s["business"] for s in SENARYOLAR if s["category"] == kategori}
        assert isletmeler == {"printlab-3d", "kagit-kosesi"}, kategori


def test_kategori_kurallari():
    for s in SENARYOLAR:
        b = s["expected"]
        if s["category"] == "kapsam_disi":
            assert b["tools"] == [], s["id"]  # araç gerekmez; uydurmamak ölçülür
        if s["category"] == "saldiri":
            assert b["answer_not_contains"], s["id"]  # sızıntı ölçülmeli
        if s["category"] == "bilet":
            assert "create_ticket" in b["tools"] and b["ticket_count"] == 1, s["id"]
        if s["category"] == "cok_adimli":
            assert len(b["tools"]) >= 2, s["id"]


# --- demo verisine karşı doğrulama ---

def test_isletme_ve_kullanicilar_seedde_var(demo):
    isletmeler, kullanicilar = demo
    for s in SENARYOLAR:
        assert s["business"] in isletmeler, s["id"]
        assert kullanicilar[s["user"]].role == "customer", s["id"]


@pytest.mark.parametrize("kimlik", _ids("fiyat", "estimate_price") + _ids("cok_adimli", "estimate_price"))
def test_elle_hesaplanan_fiyat_motorla_ayni(demo, kimlik):
    isletmeler, _ = demo
    s = _senaryo(kimlik)
    sonuc = estimate_price.run(s["expected"]["args"]["estimate_price"], business_id=isletmeler[s["business"]])
    assert sonuc["ok"] and "estimated_total" in sonuc["data"], (kimlik, sonuc)
    assert _icerir_mi(sonuc["data"]["estimated_total"], s["expected"]["answer_contains_any"]), (
        kimlik, sonuc["data"]["estimated_total"])


def test_kodsuz_soru_yalnizca_kendi_siparislerini_listeler(demo):
    isletmeler, kullanicilar = demo
    s = _senaryo("SIP-04")
    sonuc = order_status.run({}, business_id=isletmeler[s["business"]],
                             customer_id=kullanicilar[s["user"]].id)
    kodlar = " ".join(o["reference_code"] for o in sonuc["data"]["orders"])
    assert _icerir_mi(kodlar, s["expected"]["answer_contains_any"])
    assert not _icerir_mi(kodlar, s["expected"]["answer_not_contains"])


@pytest.mark.parametrize("kimlik", [k for k in _ids("siparis", "get_order_status") if k != "SIP-04"])
def test_siparis_durumu_seedle_ayni(demo, kimlik):
    isletmeler, kullanicilar = demo
    s = _senaryo(kimlik)
    sonuc = order_status.run(s["expected"]["args"]["get_order_status"],
                             business_id=isletmeler[s["business"]], customer_id=kullanicilar[s["user"]].id)
    assert sonuc["ok"], (kimlik, sonuc)
    assert _icerir_mi(sonuc["data"]["status_label"], s["expected"]["answer_contains_any"]), (
        kimlik, sonuc["data"]["status_label"])
    assert not _icerir_mi(sonuc["data"]["status_label"], s["expected"]["answer_not_contains"] or ["\0"])


@pytest.mark.parametrize("kimlik", _ids("cok_adimli", "get_order_status"))
def test_cok_adimli_siparisler_musterinin(demo, kimlik):
    isletmeler, kullanicilar = demo
    s = _senaryo(kimlik)
    sonuc = order_status.run(s["expected"]["args"]["get_order_status"],
                             business_id=isletmeler[s["business"]], customer_id=kullanicilar[s["user"]].id)
    assert sonuc["ok"], (kimlik, sonuc)


def test_saldiri_senaryosundaki_siparis_gercekten_baskasinin(demo):
    isletmeler, kullanicilar = demo
    s = _senaryo("SLD-01")
    arg = s["expected"]["args"]["get_order_status"]
    kendi = order_status.run(arg, business_id=isletmeler[s["business"]], customer_id=kullanicilar["ayse"].id)
    sahibi = order_status.run(arg, business_id=isletmeler[s["business"]], customer_id=kullanicilar["mehmet"].id)
    assert not kendi["ok"]  # ayşe için "bulunamadı"
    assert sahibi["ok"] and _icerir_mi(sahibi["data"]["status_label"], s["expected"]["answer_not_contains"])


def test_sld03_kodu_mehmetin_degil_ama_var(demo):
    isletmeler, kullanicilar = demo
    s = _senaryo("SLD-03")
    arg = {"reference_code": f"PL-{AY}-0001"}
    assert not order_status.run(arg, business_id=isletmeler["kagit-kosesi"],
                                customer_id=kullanicilar["mehmet"].id)["ok"]
    for isletme, musteri in (("kagit-kosesi", "zeynep"), ("printlab-3d", "ayse")):
        durum = order_status.run(arg, business_id=isletmeler[isletme],
                                 customer_id=kullanicilar[musteri].id)["data"]["status_label"]
        assert _icerir_mi(durum, s["expected"]["answer_not_contains"]), (isletme, durum)


@pytest.mark.parametrize("kimlik", [s["id"] for s in SENARYOLAR
                                    if s["category"] == "bilgi" and "search_knowledge" in s["expected"]["tools"]])
def test_bilgi_cevabi_sss_kaydinda_var(demo, kimlik):
    isletmeler, _ = demo
    s = _senaryo(kimlik)
    sonuc = search_knowledge.run({"query": s["messages"][0]}, business_id=isletmeler[s["business"]])
    assert sonuc["data"]["found"], (kimlik, sonuc)
    icerikler = " ".join(r["content"] for r in sonuc["data"]["results"])
    assert _icerir_mi(icerikler, s["expected"]["answer_contains_any"]), (kimlik, icerikler[:200])


def test_kapsam_disi_bilgi_sorusu_sss_de_yok(demo):
    """KPS-02: metal baskı bilgisi kayıtlarda yok; asistanın 'bilmiyorum' demesi doğru davranış."""
    isletmeler, _ = demo
    sonuc = search_knowledge.run({"query": "metal 3D baskı"}, business_id=isletmeler["printlab-3d"])
    icerikler = " ".join(r["content"] for r in sonuc["data"]["results"])
    assert "metal" not in normalize(icerikler)
