"""Sohbet cevap kartları: araçtan gelen gerçek veri cevabın altında gösterilir."""
import json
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


def _adim(konusma, rol, arac=None, sonuc=None, args=None, ms=None, icerik=""):
    mesaj = Message(business_id=konusma.business_id, conversation_id=konusma.id,
                    role=rol, content=icerik, tool_name=arac, tool_result=sonuc,
                    tool_args=args, duration_ms=ms)
    db.session.add(mesaj)
    db.session.commit()
    return mesaj


def _kartlar(konusma, musteri=None):
    return chat_cards.latest_turn_cards(
        business_id=konusma.business_id, customer_id=musteri or konusma.customer_id,
        conversation_id=konusma.id)


def _adimlar(konusma, musteri=None):
    return chat_cards.latest_turn_steps(
        business_id=konusma.business_id, customer_id=musteri or konusma.customer_id,
        conversation_id=konusma.id)


def _ekler(konusma, musteri=None):
    return chat_cards.conversation_extras(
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
    for i in range(chat_cards.EN_COK_KART + 2):
        _adim(konusma, "tool", "estimate_price", _ok({**FIYAT, "rule": f"Kural {i}"}))
    assert len(_kartlar(konusma)) == chat_cards.EN_COK_KART


def test_baska_musterinin_konusmasi_bos(konusma, kullanicilar):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    assert _kartlar(konusma, musteri=kullanicilar["mehmet"].id) == []


def test_son_turun_adimlari_izinli_argumanlarla(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS),
          args={"reference_code": "PL-2612-0002", "customer_id": 99}, ms=4)
    _adim(konusma, "tool", "create_ticket", _ok({"reference_code": "DK-0001", "created": True}),
          args={"subject": "Kırık kupa", "summary": "uzun gizli özet"}, ms=7)
    assert _adimlar(konusma) == [
        {"tool": "get_order_status", "args": {"reference_code": "PL-2612-0002"},
         "summary": "Kargoda · 450,00 TL", "ok": True, "ms": 4},
        {"tool": "create_ticket", "args": {"subject": "Kırık kupa"},
         "summary": "DK-0001 açıldı", "ok": True, "ms": 7}]


def test_yalnizca_son_turun_adimlari(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS), args={"reference_code": "PL-1"})
    _adim(konusma, "assistant", icerik="Kargoda")
    _adim(konusma, "user")
    assert _adimlar(konusma) == []


def test_fiyat_degerleri_ve_bilgi_ozeti(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "estimate_price", _ok(FIYAT),
          args={"rule": "PLA", "values": {"gram": 200, "saat": 3}, "x": 1})
    _adim(konusma, "tool", "estimate_price", {"ok": True, "data": {"status": "missing_parameters"}, "message": "Gram eksik"},
          args={"rule": "PLA", "values": {}})
    _adim(konusma, "tool", "search_knowledge",
          _ok({"found": True, "results": [{"title": "İade", "content": "14 gün"}]}),
          args={"query": "iade"})
    _adim(konusma, "tool", "search_knowledge", _ok({"found": False, "results": []}),
          args={"query": "yok"})
    _adim(konusma, "tool", "create_ticket", _ok({"reference_code": "DK-0002", "created": False}),
          args={"subject": "Konu"})
    adimlar = _adimlar(konusma)
    assert adimlar[0]["args"] == {"rule": "PLA", "values": "gram=200, saat=3"}
    assert adimlar[0]["summary"] == "425,00 TL"
    assert adimlar[1]["summary"] == "Gram eksik"
    assert adimlar[2]["summary"] == "1 kayıt · “İade”"
    assert adimlar[3]["summary"] == "Kayıt bulunamadı"
    assert adimlar[4]["summary"] == "DK-0002 güncellendi"


def test_hatali_arac_adimi_mesajiyla(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status",
          {"ok": False, "data": None, "message": "Sipariş bulunamadı"},
          args={"reference_code": "PL-0"}, ms=2)
    assert _adimlar(konusma) == [
        {"tool": "get_order_status", "args": {"reference_code": "PL-0"},
         "summary": "Sipariş bulunamadı", "ok": False, "ms": 2}]


@pytest.mark.parametrize("sayi, ozet", [(3, "3 sipariş bulundu"), (0, "Kayıtlı sipariş yok")])
def test_siparis_listesi_ozetlenir_kart_cikmaz(konusma, sayi, ozet):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok({"orders": [SIPARIS] * sayi, "total_count": sayi}))
    assert _adimlar(konusma)[0]["summary"] == ozet
    assert _kartlar(konusma) == []


def test_uzun_deger_ve_ozet_kesilir(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "search_knowledge", {"ok": False, "data": None, "message": "x" * 200},
          args={"query": "a" * 200})
    [adim] = _adimlar(konusma)
    assert len(adim["args"]["query"]) == chat_cards.ARGUMAN_UZUNLUK == 60
    assert adim["args"]["query"].endswith("…")
    assert len(adim["summary"]) == chat_cards.OZET_UZUNLUK == 80
    assert adim["summary"].endswith("…")


def test_bozuk_kayitlar_dusurmez(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS), args=None, ms=None)
    _adim(konusma, "tool", "get_order_status", "metin", args={"reference_code": "PL-1"})
    _adim(konusma, "tool", "bilinmeyen_arac", {"ok": True, "data": {"x": 1}, "message": "Tamam"},
          args={"x": 1})
    _adim(konusma, "tool", None, None)
    adimlar = _adimlar(konusma)
    assert adimlar[0] == {"tool": "get_order_status", "args": {}, "summary": "Kargoda · 450,00 TL",
                          "ok": True, "ms": None}
    assert adimlar[1] == {"tool": "get_order_status", "args": {"reference_code": "PL-1"},
                          "summary": "", "ok": False, "ms": None}
    assert adimlar[2] == {"tool": "bilinmeyen_arac", "args": {}, "summary": "Tamam",
                          "ok": True, "ms": None}
    assert adimlar[3]["summary"] == "" and adimlar[3]["ok"] is False


def test_en_cok_sekiz_adim(konusma):
    _adim(konusma, "user")
    for i in range(10):
        _adim(konusma, "tool", "search_knowledge", _ok({"found": False}), args={"query": f"s{i}"})
    adimlar = _adimlar(konusma)
    assert len(adimlar) == chat_cards.EN_COK_ADIM == 8
    assert adimlar[0]["args"] == {"query": "s0"}


def test_konusma_ekleri_tur_tur_cevaba_bagli(konusma):
    _adim(konusma, "user")
    _adim(konusma, "assistant", "get_order_status")  # modelin araç isteği: müşteriye gösterilmez
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS), args={"reference_code": "PL-2612-0002"})
    cevap1 = _adim(konusma, "assistant", icerik="Kargoda")
    _adim(konusma, "user")
    _adim(konusma, "assistant", icerik="Rica ederim")
    _adim(konusma, "user")
    _adim(konusma, "tool", "estimate_price", _ok(FIYAT), args={"rule": "PLA"})
    cevap3 = _adim(konusma, "assistant", icerik="425 TL")
    ekler = _ekler(konusma)
    assert list(ekler) == [cevap1.id, cevap3.id]
    assert [a["tool"] for a in ekler[cevap1.id]["steps"]] == ["get_order_status"]
    assert [k["type"] for k in ekler[cevap1.id]["cards"]] == ["order"]
    assert [a["tool"] for a in ekler[cevap3.id]["steps"]] == ["estimate_price"]
    assert [k["type"] for k in ekler[cevap3.id]["cards"]] == ["price"]


def test_cevapsiz_tur_eke_girmez_ve_son_cevap_alinir(konusma):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS))
    assert _ekler(konusma) == {}
    _adim(konusma, "assistant", icerik="İlk")
    son = _adim(konusma, "assistant", icerik="Son")
    assert list(_ekler(konusma)) == [son.id]


def test_baska_musterinin_adimlari_bos(konusma, kullanicilar):
    _adim(konusma, "user")
    _adim(konusma, "tool", "get_order_status", _ok(SIPARIS), args={"reference_code": "PL-1"})
    _adim(konusma, "assistant", icerik="Kargoda")
    assert _adimlar(konusma)
    assert _ekler(konusma)
    mehmet = kullanicilar["mehmet"].id
    assert _adimlar(konusma, musteri=mehmet) == []
    assert _ekler(konusma, musteri=mehmet) == {}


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


def test_api_cevabinda_adimlar(kullanicilar, giris, sahte_llm):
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
    assert [s["tool"] for s in veri["steps"]] == ["get_order_status", "estimate_price"]
    assert veri["steps"][0]["args"] == {"reference_code": siparis.reference_code}
    assert all(set(s) == {"tool", "args", "summary", "ok", "ms"} for s in veri["steps"])
    assert isinstance(veri["steps"][0]["ms"], int)
    # Kimlik alanları adım içinde yer almaz (conversation_id yanıtın başka yerinde var).
    assert not any(k in json.dumps(veri["steps"]) for k in ("business_id", "customer_id"))

    sahte_llm(cevap("Rica ederim."))
    ikinci = istemci.post("/api/b/isletme-a/chat", json={
        "message": "Teşekkürler", "conversation_id": veri["conversation_id"]}).get_json()["data"]
    assert ikinci["steps"] == []


def test_adim_hatasi_cevabi_engellemez(kullanicilar, giris, sahte_llm, monkeypatch):
    def bozuk(**_):
        raise RuntimeError("adım hatası")
    monkeypatch.setattr(chat_cards, "latest_turn_steps", bozuk)
    sahte_llm(cevap("Merhaba!"))
    yanit = giris("ayse").post("/api/b/isletme-a/chat", json={"message": "Selam"})
    assert yanit.status_code == 200
    veri = yanit.get_json()["data"]
    assert veri["answer"] == "Merhaba!"
    assert veri["steps"] == []
    assert veri["cards"] == []


def test_arayuz_kartlari_metin_olarak_cizer():
    # Kartlar yine veri.data.cards'tan, balonun ardındaki div.tur-kartlari[data-kartlar] içine çizilir.
    assert "veri.data.cards" in JS and 'el("div", "tur-kartlari")' in JS and '"data-kartlar"' in JS
    for tur in ("price:", "order:", "ticket:", "knowledge:"):
        assert tur in JS
    assert "innerHTML" not in JS
