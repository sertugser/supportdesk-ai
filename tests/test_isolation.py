"""İşletmeler arası veri izolasyonu (SD-12/A): servis katmanı.

A işletmesinin verisi B işletmesinin business_id'siyle istenir; her fonksiyon
"kayıt yok" ile aynı sonucu vermelidir. Servis katmanına yeni bir fonksiyon
eklenip buraya senaryosu yazılmazsa test kırmızıya döner.

Araç argümanı senaryoları araç testlerinde; URL, API gövdesi ve panel sayfası
senaryoları SD-04/B ve SD-09 ile eklenecek.
"""
import inspect

import pytest

from app.extensions import db
from app.models import (
    ApiKey,
    ApiRequest,
    Business,
    Conversation,
    Feedback,
    KnowledgeEntry,
    Message,
    Order,
    PricingRule,
    Product,
    Ticket,
    User,
)
from app.services import (
    agent_log,
    api_keys,
    feedback,
    reports,
    chat_cards,
    chat_suggestions,
    conversations,
    knowledge,
    orders,
    pricing,
    pricing_rules,
    products,
    tickets,
    usage,
)

# İşletmeye göre filtrelenen modüller. accounts kullanıcı hesabıdır, işletmesi yoktur.
MODULLER = (agent_log, api_keys, chat_cards, feedback, reports, chat_suggestions, conversations, knowledge, orders, pricing, pricing_rules, products, tickets, usage)


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    """Bütün veriler A işletmesinindir; B işletmesi boştur."""
    a = Business(owner=_kullanici("sahip_a", "owner"), name="A", slug="isletme-a")
    b = Business(owner=_kullanici("sahip_b", "owner"), name="B", slug="isletme-b")
    musteri = _kullanici("musteri", "customer")
    db.session.add_all([a, b])
    db.session.commit()

    siparis = Order(business_id=a.id, customer_id=musteri.id, reference_code="PL-1")
    urun = Product(business_id=a.id, name="Kupa", unit_price_kurus=100)
    bilgi = KnowledgeEntry(business_id=a.id, title="İade", content="14 gün")
    konusma = Conversation(business_id=a.id, customer_id=musteri.id)
    kural = PricingRule(business_id=a.id, name="Kartvizit", rule_type="fixed", base_kurus=500)
    db.session.add_all([siparis, urun, bilgi, konusma, kural])
    db.session.commit()
    kayit = Ticket(business_id=a.id, customer_id=musteri.id, conversation_id=konusma.id,
                   reference_code="DK-0001", subject="Konu")
    mesaj = Message(business_id=a.id, conversation_id=konusma.id, role="user",
                    input_tokens=7)
    db.session.add_all([kayit, mesaj])
    db.session.commit()
    db.session.add(Message(business_id=a.id, conversation_id=konusma.id, role="tool",
                           tool_name="create_ticket",
                           tool_result={"ok": True, "data": {"reference_code": "DK-0001"}}))
    cevap = Message(business_id=a.id, conversation_id=konusma.id, role="assistant",
                    content="Kaydınız açıldı.")
    db.session.add(cevap)
    db.session.commit()
    db.session.add(Feedback(business_id=a.id, message_id=cevap.id, customer_id=musteri.id,
                            rating=-1))
    db.session.commit()

    anahtar = ApiKey(business_id=a.id, name="Site", prefix="sda_ornek", key_hash="ozet")
    db.session.add(anahtar)
    db.session.commit()
    istek = ApiRequest(business_id=a.id, api_key_id=anahtar.id)
    db.session.add(istek)
    db.session.commit()

    return {
        "anahtar": anahtar.id, "istek": istek.id,
        "a": a.id, "b": b.id, "musteri": musteri.id, "siparis": siparis.id,
        "urun": urun.id, "bilgi": bilgi.id, "konusma": konusma.id, "kayit": kayit.id,
        "kural": kural.id, "cevap": cevap.id,
    }


# fonksiyon -> (business_id dışındaki argümanlar, başka işletme için beklenen sonuç)
SENARYOLAR = {
    api_keys.list_keys: (lambda v: {}, []),
    api_keys.revoke_key: (lambda v: {"key_id": v["anahtar"]}, None),
    api_keys.start_request: (lambda v: {"key_id": v["anahtar"], "daily_limit": 5}, None),
    api_keys.add_tokens: (
        lambda v: {"request_id": v["istek"], "input_tokens": 1, "output_tokens": 1}, False),
    chat_suggestions.suggestions: (
        lambda v: {"customer_id": v["musteri"],
                   "tools": ("get_order_status", "estimate_price", "search_knowledge")}, []),
    chat_cards.latest_turn_cards: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"]}, []),
    chat_cards.latest_turn_steps: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"]}, []),
    chat_cards.conversation_extras: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"]}, {}),
    agent_log.list_conversations: (lambda v: {}, []),
    agent_log.get_conversation: (lambda v: {"conversation_id": v["konusma"]}, None),
    agent_log.conversation_turns: (lambda v: {"conversation_id": v["konusma"]}, []),
    feedback.rate_message: (
        lambda v: {"customer_id": v["musteri"], "message_id": v["cevap"], "rating": -1}, None),
    feedback.latest_answer_id: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"]}, None),
    feedback.list_negative: (lambda v: {}, []),
    reports.unanswered: (lambda v: {}, []),
    feedback.counts: (lambda v: {}, {"olumlu": 0, "olumsuz": 0}),
    conversations.get_conversation: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"]}, None),
    conversations.add_user_message: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"],
                   "text": "Başka"}, None),
    conversations.history: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"],
                   "limit": 5}, []),
    knowledge.list_entries: (lambda v: {}, []),
    knowledge.get_entry: (lambda v: {"entry_id": v["bilgi"]}, None),
    knowledge.update_entry: (
        lambda v: {"entry_id": v["bilgi"], "title": "Başka", "content": "Başka"}, None),
    knowledge.delete_entry: (lambda v: {"entry_id": v["bilgi"]}, False),
    orders.get_customer_order: (
        lambda v: {"customer_id": v["musteri"], "reference_code": "PL-1"}, None),
    orders.list_customer_orders: (lambda v: {"customer_id": v["musteri"]}, []),
    orders.get_order: (lambda v: {"order_id": v["siparis"]}, None),
    orders.list_orders: (lambda v: {}, []),
    orders.create_order: (
        lambda v: {"customer_id": v["musteri"],
                   "items": [{"product_id": v["urun"], "quantity": 1}]}, None),
    orders.cancel_customer_order: (
        lambda v: {"customer_id": v["musteri"], "reference_code": "PL-1"}, None),
    orders.update_order_status: (
        lambda v: {"order_id": v["siparis"], "status": "cancelled"}, None),
    products.list_products: (lambda v: {"include_inactive": True}, []),
    products.get_product: (
        lambda v: {"product_id": v["urun"], "include_inactive": True}, None),
    products.update_product: (
        lambda v: {"product_id": v["urun"], "name": "Başka", "description": "",
                   "unit_price_kurus": 1, "unit_label": "adet"}, None),
    products.set_product_active: (
        lambda v: {"product_id": v["urun"], "active": False}, None),
    tickets.open_or_update_ticket: (
        lambda v: {"customer_id": v["musteri"], "conversation_id": v["konusma"],
                   "subject": "Başka", "summary": "Başka"}, (None, False)),
    tickets.list_tickets: (lambda v: {}, []),
    tickets.get_ticket: (lambda v: {"ticket_id": v["kayit"]}, None),
    tickets.update_ticket: (
        lambda v: {"ticket_id": v["kayit"], "status": "closed", "owner_note": ""}, None),
    tickets.add_reply: (
        lambda v: {"ticket_id": v["kayit"], "content": "Başka"}, None),
    tickets.count_open_tickets: (lambda v: {}, 0),
    pricing.list_active_rules: (lambda v: {}, []),
    pricing.list_product_rules: (lambda v: {}, []),
    pricing_rules.list_rules: (lambda v: {}, []),
    pricing_rules.get_rule: (lambda v: {"rule_id": v["kural"]}, None),
    pricing_rules.update_rule: (
        lambda v: {"rule_id": v["kural"], "name": "Başka", "rule_type": "fixed",
                   "base_kurus": 1}, None),
    pricing_rules.set_rule_active: (lambda v: {"rule_id": v["kural"], "active": False}, None),
    usage.count_customer_messages_today: (lambda v: {"customer_id": v["musteri"]}, 0),
    usage.message_limit_reached: (
        lambda v: {"customer_id": v["musteri"], "limit": 1}, False),
    usage.token_usage_today: (
        lambda v: {"limit": 10, "warn_ratio": 0.5},
        {"used": 0, "limit": 10, "warning": False, "exceeded": False}),
}


# Başka kayda başvurmayan ekleme fonksiyonları: "başkasının verisi" diye bir
# senaryoları yoktur, yalnızca verilen işletmeye yazdıkları aşağıda sınanır.
YALNIZCA_EKLEYEN = (products.create_product, knowledge.create_entry,
                    pricing_rules.create_rule, api_keys.create_key)

# Veritabanına gitmeyen hesap fonksiyonları: kendilerine verilen (zaten işletmeye
# göre süzülmüş) kural listesi üzerinde çalışırlar, business_id almazlar.
YALNIZCA_HESAPLAYAN = (
    pricing.normalize, pricing.ile_lik, pricing.find_product, pricing.product_values,
    pricing.find_rule, pricing.rule_for_values, pricing.rule_parameters, pricing.calculate,
    pricing_rules.temizle, pricing_rules.taslak, pricing.order_summary, agent_log.arac_adi, reports.group_questions, usage.day_start,
)

# İşletmeyi anahtardan bulan fonksiyon: business_id almaz, döndürür (tests/test_public_api.py).
KIMLIK_COZEN = (api_keys.authenticate,)


def _ad(fonksiyon):
    return f"{fonksiyon.__module__.rsplit('.', 1)[-1]}.{fonksiyon.__name__}"


def _herkese_acik_fonksiyonlar():
    return [
        nesne
        for modul in MODULLER
        for ad, nesne in inspect.getmembers(modul, inspect.isfunction)
        if not ad.startswith("_") and nesne.__module__ == modul.__name__
    ]


def test_her_servis_fonksiyonunun_senaryosu_var():
    eksik = [_ad(f) for f in _herkese_acik_fonksiyonlar()
             if f not in SENARYOLAR and f not in YALNIZCA_EKLEYEN
             and f not in YALNIZCA_HESAPLAYAN and f not in KIMLIK_COZEN]
    assert eksik == []


@pytest.mark.parametrize("fonksiyon", YALNIZCA_HESAPLAYAN, ids=_ad)
def test_hesap_fonksiyonlari_veritabanina_gitmez(fonksiyon):
    kaynak = inspect.getsource(fonksiyon)
    assert "business_id" not in inspect.signature(fonksiyon).parameters
    assert "db.session" not in kaynak and ".query(" not in kaynak


@pytest.mark.parametrize("fonksiyon", SENARYOLAR, ids=_ad)
def test_business_id_zorunlu_ve_isimli(fonksiyon):
    parametre = inspect.signature(fonksiyon).parameters["business_id"]
    assert parametre.kind is inspect.Parameter.KEYWORD_ONLY
    assert parametre.default is inspect.Parameter.empty


@pytest.mark.parametrize("fonksiyon", SENARYOLAR, ids=_ad)
def test_baska_isletmenin_kimligiyle_veri_gelmez(veri, fonksiyon):
    argumanlar, beklenen = SENARYOLAR[fonksiyon]
    assert fonksiyon(business_id=veri["b"], **argumanlar(veri)) == beklenen
    # A'nın kaydı değişmedi, B için yeni kayıt açılmadı.
    assert db.session.query(Ticket.business_id, Ticket.subject).all() == [(veri["a"], "Konu")]


@pytest.mark.parametrize("fonksiyon", SENARYOLAR, ids=_ad)
def test_dogru_isletme_kimligiyle_veri_gelir(veri, fonksiyon):
    """Kontrol: yukarıdaki boş sonuç veri yokluğundan değil, filtreden geliyor."""
    argumanlar, beklenen = SENARYOLAR[fonksiyon]
    assert fonksiyon(business_id=veri["a"], **argumanlar(veri)) != beklenen


def test_yeni_urun_yalnizca_verilen_isletmeye_yazilir(veri):
    products.create_product(business_id=veri["b"], name="B ürünü", description="",
                            unit_price_kurus=5, unit_label="adet")
    assert [u.name for u in products.list_products(business_id=veri["b"])] == ["B ürünü"]
    assert [u.name for u in products.list_products(business_id=veri["a"])] == ["Kupa"]


def test_yeni_bilgi_yalnizca_verilen_isletmeye_yazilir(veri):
    knowledge.create_entry(business_id=veri["b"], title="B kargo", content="2 gün")
    assert [k.title for k in knowledge.list_entries(business_id=veri["b"])] == ["B kargo"]
    assert [k.title for k in knowledge.list_entries(business_id=veri["a"])] == ["İade"]


def test_yeni_kural_yalnizca_verilen_isletmeye_yazilir(veri):
    pricing_rules.create_rule(business_id=veri["b"], name="B baskı", rule_type="fixed",
                              base_kurus=100)
    assert [k.name for k in pricing_rules.list_rules(business_id=veri["b"])] == ["B baskı"]
    assert [k.name for k in pricing_rules.list_rules(business_id=veri["a"])] == ["Kartvizit"]


def test_yeni_api_anahtari_yalnizca_verilen_isletmeye_yazilir(veri):
    kayit, duz = api_keys.create_key(business_id=veri["b"], name="B sitesi")
    assert api_keys.authenticate(duz).business_id == veri["b"]
    assert [s["key"].name for s in api_keys.list_keys(business_id=veri["b"])] == ["B sitesi"]
    assert [s["key"].name for s in api_keys.list_keys(business_id=veri["a"])] == ["Site"]
