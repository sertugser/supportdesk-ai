"""Sohbet cevap kartları: araçtan gelen gerçek veri cevabın altında gösterilir."""
from pathlib import Path

import pytest

from app.extensions import db
from app.models import Conversation, Message
from app.services import chat_cards, orders, products
from tests.sahte_llm import cevap

JS = (Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "chat.js").read_text(encoding="utf-8")


@pytest.fixture
def konusma(kullanicilar):
    k = Conversation(business_id=kullanicilar["a"].id, customer_id=kullanicilar["ayse"].id)
    db.session.add(k)
    db.session.commit()
    return k


def _adim(konusma, rol, arac=None, sonuc=None):
    db.session.add(Message(business_id=konusma.business_id, conversation_id=konusma.id,
                           role=rol, tool_name=arac, tool_result=sonuc))
    db.session.commit()


def _kartlar(konusma, musteri=None):
    return chat_cards.latest_turn_cards(
        business_id=konusma.business_id, customer_id=musteri or konusma.customer_id,
        conversation_id=konusma.id)


def _ok(veri):
    return {"ok": True, "data": veri, "message": ""}


SIPARIS = {"reference_code": "PL-2612-0002", "status": "shipped", "status_label": "Kargoda",
           "estimated_delivery": "2026-12-18", "total": "450,00 TL"}
FIYAT = {"status": "estimated", "rule": "PLA", "estimated_total": "425,00 TL",
         "steps": ["Temel ücret: 50,00 TL", "gram: 200 gram x 1,50 TL = 300,00 TL",
                   "Tahmini toplam: 425,00 TL"]}


def test_siparis_karti_asama_seridiyle(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    [kart] = _kartlar(konusma)
    assert kart["type"] == "order" and kart["reference_code"] == "PL-2612-0002"
    assert kart["status"] == "shipped" and kart["cancelled"] is False
    assert kart["estimated_delivery"] == "18.12.2026" and kart["total"] == "450,00 TL"
    assert [a["label"] for a in kart["stages"]] == ["Hazırlanıyor", "Basılıyor", "Kargoda", "Teslim edildi"]


def test_iptal_siparis_seritte_degil_etiketle(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status",
          _ok({**SIPARIS, "status": "cancelled", "status_label": "İptal", "estimated_delivery": None}))
    [kart] = _kartlar(konusma)
    assert kart["cancelled"] is True and kart["estimated_delivery"] is None


def test_fiyat_karti_adimlar_ve_toplam_ayri(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "estimate_price", _ok(FIYAT))
    [kart] = _kartlar(konusma)
    assert kart == {"type": "price", "rule": "PLA", "total": "425,00 TL",
                    "steps": ["Temel ücret: 50,00 TL", "gram: 200 gram x 1,50 TL = 300,00 TL"]}


def test_kayit_ve_bilgi_kartlari(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "search_knowledge",
          _ok({"found": True, "results": [{"title": "Teslim süresi", "content": "3-5 gün"}]}))
    _adim(konusma, "tool", "create_ticket", _ok({"reference_code": "DK-0003", "created": True}))
    assert _kartlar(konusma) == [
        {"type": "knowledge", "title": "Teslim süresi"},
        {"type": "ticket", "reference_code": "DK-0003", "created": True},
    ]


@pytest.mark.parametrize("arac, sonuc", [
    ("get_order_status", {"ok": False, "data": None, "message": "Bulunamadı"}),
    ("estimate_price", _ok({"status": "missing_parameters", "rule": "PLA", "missing": []})),
    ("estimate_price", _ok({"status": "choose_rule", "rules": []})),
    ("search_knowledge", _ok({"found": False, "results": []})),
    ("bilinmeyen_arac", _ok({"x": 1})),
    ("get_order_status", "bozuk"),
    ("get_order_status", None),
])
def test_basarisiz_ya_da_eksik_sonuctan_kart_cikmaz(konusma, arac, sonuc):
    _adim(konusma, "user")
    _adim(konusma, "tool", arac, sonuc)
    assert _kartlar(konusma) == []


def test_yalnizca_son_turun_kartlari(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    _adim(konusma, "assistant")
    _adim(konusma, "user")
    assert _kartlar(konusma) == []
    _adim(konusma, "tool", "estimate_price", _ok(FIYAT))
    assert [k["type"] for k in _kartlar(konusma)] == ["price"]


def test_ayni_sonuc_tek_kart_ve_ust_sinir(konusma):
    _adim(konusma, "user")
    for _ in range(2):
        _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    assert len(_kartlar(konusma)) == 1
    for i in range(6):
        _adim(konusma, "tool", "estimate_price", _ok({**FIYAT, "rule": f"Kural {i}"}))
    assert len(_kartlar(konusma)) == chat_cards.EN_COK_KART


def test_baska_musterinin_konusmasi_bos(konusma, kullanicilar):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    assert _kartlar(konusma, musteri=kullanicilar["mehmet"].id) == []


def test_api_cevabinda_gercek_araclardan_kartlar(kullanicilar, giris, sahte_llm):
    """Gerçek API, ajan, araç ve servis; yalnızca model sahte."""
    a, ayse = kullanicilar["a"], kullanicilar["ayse"]
    siparis = orders.create_order(business_id=a.id, customer_id=ayse.id,
                                  items=[{"description": "Kupa", "quantity": 2, "unit_price_kurus": 5000}])
    products.create_product(business_id=a.id, name="Kupa", description="",
                            unit_price_kurus=5000, unit_label="adet")
    sahte_llm(
        cevap(calls=[("get_order_status", {"reference_code": siparis.reference_code}),
                     ("estimate_price", {"rule": "Kupa", "values": {"adet": 3}})]),
        cevap("Siparişiniz hazırlanıyor; 3 kupa 150 TL."),
    )
    istemci = giris("ayse")
    veri = istemci.post("/api/b/isletme-a/chat", json={"message": "Siparişim ve 3 kupa?"}).get_json()["data"]
    assert [k["type"] for k in veri["cards"]] == ["order", "price"]
    assert veri["cards"][0]["reference_code"] == siparis.reference_code
    assert veri["cards"][1]["total"] == "150,00 TL"

    sahte_llm(cevap("Rica ederim."))
    ikinci = istemci.post("/api/b/isletme-a/chat", json={
        "message": "Teşekkürler", "conversation_id": veri["conversation_id"]}).get_json()["data"]
    assert ikinci["cards"] == []


def test_kart_hatasi_cevabi_engellemez(kullanicilar, giris, sahte_llm, monkeypatch):
    def bozuk(**_):
        raise RuntimeError("kart hatası")
    monkeypatch.setattr(chat_cards, "latest_turn_cards", bozuk)
    sahte_llm(cevap("Merhaba!"))
    yanit = giris("ayse").post("/api/b/isletme-a/chat", json={"message": "Selam"})
    assert yanit.status_code == 200
    assert yanit.get_json()["data"]["answer"] == "Merhaba!"
    assert yanit.get_json()["data"]["cards"] == []


def test_arayuz_kartlari_metin_olarak_cizer():
    assert "self.kartlar(veri.data.cards)" in JS
    for tur in ("price:", "order:", "ticket:", "knowledge:"):
        assert tur in JS
    assert "innerHTML" not in JS
