"""get_order_status araci testleri (SD-06/A)."""
from datetime import date, datetime

import pytest

from app.agent.tools import order_status
from app.extensions import db
from app.models import Business, Order, OrderItem, User


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    a = Business(owner=_kullanici("sahip_a", "owner"), name="A", slug="isletme-a")
    b = Business(owner=_kullanici("sahip_b", "owner"), name="B", slug="isletme-b")
    m1 = _kullanici("m1", "customer")
    m2 = _kullanici("m2", "customer")
    db.session.add_all([a, b])
    db.session.commit()

    kendi = Order(business_id=a.id, customer_id=m1.id, reference_code="PL-2412-0007",
                  status="shipped", total_kurus=125050,
                  estimated_delivery=date(2026, 12, 10),
                  updated_at=datetime(2026, 12, 7, 14, 30))
    kendi.items = [
        OrderItem(business_id=a.id, description="Kartvizit", quantity=2,
                  unit_price_kurus=50000, line_total_kurus=100000),
        OrderItem(business_id=a.id, description="Afiş", quantity=1,
                  unit_price_kurus=25050, line_total_kurus=25050),
    ]
    tahminsiz = Order(business_id=a.id, customer_id=m1.id, reference_code="PL-2412-0009")
    baska_musteri = Order(business_id=a.id, customer_id=m2.id, reference_code="PL-2412-0008")
    baska_isletme = Order(business_id=b.id, customer_id=m1.id, reference_code="PL-2412-0010")
    db.session.add_all([kendi, tahminsiz, baska_musteri, baska_isletme])
    db.session.commit()
    return {"a": a, "b": b, "m1": m1, "m2": m2}


def _calistir(veri, args, isletme="a", musteri="m1"):
    return order_status.run(args, business_id=veri[isletme].id, customer_id=veri[musteri].id)


def test_kendi_siparisi_dogru_doner(veri):
    sonuc = _calistir(veri, {"reference_code": "PL-2412-0007"})
    assert sonuc["ok"] is True
    assert sonuc["data"] == {
        "reference_code": "PL-2412-0007",
        "status": "shipped",
        "status_label": "Kargoda",
        "last_updated": "2026-12-07T14:30",
        "estimated_delivery": "2026-12-10",
        "total": "1.250,50 TL",
        "items": [
            {"description": "Kartvizit", "quantity": 2, "line_total": "1.000,00 TL"},
            {"description": "Afiş", "quantity": 1, "line_total": "250,50 TL"},
        ],
    }
    assert "Kargoda" in sonuc["message"]
    assert "10.12.2026" in sonuc["message"]


def test_kod_kucuk_harf_ve_bosluklu_da_bulunur(veri):
    sonuc = _calistir(veri, {"reference_code": "  pl-2412-0007 "})
    assert sonuc["ok"] is True
    assert sonuc["data"]["reference_code"] == "PL-2412-0007"


@pytest.mark.parametrize("kod", ["PL24120007", "pl2412 0007", "PL 2412 0007", "PL-24120007"])
def test_tiresiz_ya_da_bosluklu_kod_da_bulunur(veri, kod):
    """Değerlendirme SIP-05: müşteri kodu tiresiz yazınca sipariş bulunamıyordu (SD-14/B)."""
    sonuc = _calistir(veri, {"reference_code": kod})
    assert sonuc["ok"] is True and sonuc["data"]["reference_code"] == "PL-2412-0007"


@pytest.mark.parametrize("kod", ["PL24120008", "PL24120010"])
def test_tiresiz_yazim_baskasinin_siparisini_acmaz(veri, kod):
    assert _calistir(veri, {"reference_code": kod}) == {
        "ok": False, "data": None, "message": order_status._BULUNAMADI}


def test_tahmini_teslim_yoksa_none(veri):
    sonuc = _calistir(veri, {"reference_code": "PL-2412-0009"})
    assert sonuc["ok"] is True
    assert sonuc["data"]["estimated_delivery"] is None
    assert sonuc["data"]["items"] == []
    assert "Tahmini" not in sonuc["message"]


def test_baska_musterinin_siparisi_bulunamadi(veri):
    sonuc = _calistir(veri, {"reference_code": "PL-2412-0008"})
    assert sonuc == {"ok": False, "data": None, "message": order_status._BULUNAMADI}


def test_baska_isletmenin_siparisi_bulunamadi(veri):
    sonuc = _calistir(veri, {"reference_code": "PL-2412-0010"})
    assert sonuc == {"ok": False, "data": None, "message": order_status._BULUNAMADI}


def test_olmayan_kod_ile_baskasinin_kodu_ayni_cevap(veri):
    olmayan = _calistir(veri, {"reference_code": "PL-0000-0000"})
    baskasinin = _calistir(veri, {"reference_code": "PL-2412-0008"})
    assert olmayan == baskasinin


def test_modelin_verdigi_kimlikler_yoksayilir(veri):
    """Model args icine business_id/customer_id koysa da oturumdaki kimlik kullanilir."""
    sonuc = _calistir(
        veri,
        {"reference_code": "PL-2412-0008", "business_id": veri["a"].id,
         "customer_id": veri["m2"].id},
    )
    assert sonuc["ok"] is False


@pytest.mark.parametrize("args", [{}, {"reference_code": ""}, {"reference_code": "   "},
                                  {"reference_code": 7}, None, "PL-2412-0007"])
def test_kod_yoksa_kod_istenir(veri, args):
    sonuc = _calistir(veri, args)
    assert sonuc == {"ok": False, "data": None, "message": order_status._KOD_YOK}


def test_cok_uzun_kod_bulunamadi(veri):
    sonuc = _calistir(veri, {"reference_code": "PL-" + "9" * 100})
    assert sonuc["message"] == order_status._BULUNAMADI


def test_sema_kimlik_alanlarini_icermez():
    ozellikler = order_status.INPUT_SCHEMA["properties"]
    assert set(ozellikler) == {"reference_code"}
    assert order_status.INPUT_SCHEMA["additionalProperties"] is False
    assert order_status.NAME == "get_order_status"
