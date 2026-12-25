"""Panel sayfalarında işletmeler arası izolasyon (SD-12/A).

Demo verisiyle (scripts/seed.py) iki işletme kurulur: printlab-3d ve kagit-kosesi.
Her işletmenin sahibi, diğer işletmenin kaydına kimliğini bildiği her panel
adresinden ulaşmayı dener: ürün, fiyat kuralı, bilgi kaydı, sipariş, destek
kaydı ve konuşma. Okuma da yazma da 404 döner ve diğer işletmenin verisi hiç
değişmez.

Paneldeki kimlikli her adres ISTEKLER tablosunda olmalıdır: yeni bir sayfa
eklenip buraya yazılmazsa test_her_kimlikli_panel_adresi_sinaniyor düşer.

Demoda: pytest tests/test_isolation_pages.py -v
"""
import pytest
from flask import g

from app.agent.tools import create_ticket
from app.extensions import db
from app.models import (ApiKey, Business, Conversation, KnowledgeEntry, Message, Order,
                        OrderStatusHistory, PricingRule, Product, Ticket, TicketReply, User)
from app.services import api_keys
from scripts.seed import seed

DEMO_SIFRESI = "demo12345"  # docs/demo-accounts.md: yalnızca demo verisi için
ISLETMELER = {"printlab": "printlab-3d", "kagitkosesi": "kagit-kosesi"}

# (uç nokta, yöntem, adres, kaydın modeli, form verisi)
# Form verisi geçerlidir: izolasyon olmasaydı istek kaydı gerçekten değiştirirdi.
ISTEKLER = [
    ("owner_products.edit", "GET", "/owner/products/{id}/edit", Product, None),
    ("owner_products.edit", "POST", "/owner/products/{id}/edit", Product,
     {"name": "Ele geçirildi", "description": "", "price": "1", "unit_label": "adet"}),
    ("owner_products.set_active", "POST", "/owner/products/{id}/active", Product,
     {"active": "0"}),
    ("owner_pricing.edit", "GET", "/owner/pricing/{id}/edit", PricingRule, None),
    ("owner_pricing.edit", "POST", "/owner/pricing/{id}/edit", PricingRule,
     {"name": "Ele geçirildi", "rule_type": "fixed", "base": "1", "minimum": "",
      "rounding": "0", "submit": "Kaydet"}),
    ("owner_pricing.set_active", "POST", "/owner/pricing/{id}/active", PricingRule,
     {"active": "0"}),
    ("owner_knowledge.edit", "GET", "/owner/knowledge/{id}/edit", KnowledgeEntry, None),
    ("owner_knowledge.edit", "POST", "/owner/knowledge/{id}/edit", KnowledgeEntry,
     {"title": "Ele geçirildi", "content": "Bu kayıt değiştirildi."}),
    ("owner_knowledge.delete", "POST", "/owner/knowledge/{id}/delete", KnowledgeEntry, {}),
    ("owner_orders.detail", "GET", "/owner/orders/{id}", Order, None),
    ("owner_orders.set_status", "POST", "/owner/orders/{id}/status", Order,
     {"status": "delivered", "note": "Ele geçirildi"}),
    ("owner_tickets.detail", "GET", "/owner/tickets/{id}", Ticket, None),
    ("owner_tickets.update", "POST", "/owner/tickets/{id}", Ticket,
     {"status": "closed", "owner_note": "Ele geçirildi"}),
    ("owner_tickets.reply", "POST", "/owner/tickets/{id}/reply", Ticket,
     {"content": "Ele geçirildi"}),
    ("owner_tickets.draft", "POST", "/owner/tickets/{id}/draft", Ticket, {"decision": ""}),
    ("owner_conversations.detail", "GET", "/owner/conversations/{id}", Conversation, None),
    ("owner_api_keys.revoke", "POST", "/owner/api-keys/{id}/revoke", ApiKey, {}),
]
YONLER = [("printlab", "kagitkosesi"), ("kagitkosesi", "printlab")]  # (saldıran, hedef)


@pytest.fixture
def demo(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    seed(reset=True)
    ayse = db.session.query(User).filter_by(username="ayse").one()
    for slug in ISLETMELER.values():  # demo verisinde konuşma ve destek kaydı yok
        isletme = db.session.query(Business).filter_by(slug=slug).one()
        konusma = Conversation(business_id=isletme.id, customer_id=ayse.id)
        konusma.messages.append(Message(role="user", content=f"{slug} gizli şikâyet"))
        db.session.add(konusma)
        db.session.commit()
        sonuc = create_ticket.run({"subject": "Gizli şikâyet", "summary": "Gizli özet"},
                                  business_id=isletme.id, customer_id=ayse.id,
                                  conversation_id=konusma.id)
        assert sonuc["ok"], sonuc
        api_keys.create_key(business_id=isletme.id, name="Site")
    return {ad: db.session.query(Business.id).filter_by(slug=slug).scalar()
            for ad, slug in ISLETMELER.items()}


def _giris(app, ad):
    client = app.test_client()
    cevap = client.post("/login", data={"username": ad, "password": DEMO_SIFRESI})
    assert cevap.status_code == 302, ad
    return client


def _ilk_kayit(model, isletme_id):
    kimlik = (db.session.query(model.id).filter_by(business_id=isletme_id)
              .order_by(model.id).limit(1).scalar())
    assert kimlik is not None, f"{model.__name__} için demo kaydı yok"
    return kimlik


def _isletme_verisi(isletme_id):
    """İşletmenin paneldeki bütün kayıtları, tüm sütunlarıyla (değişiklik denetimi için)."""
    db.session.expire_all()
    siparisler = [i for (i,) in db.session.query(Order.id).filter_by(business_id=isletme_id)]
    sorgular = [db.session.query(m).filter_by(business_id=isletme_id)
                for m in (Product, PricingRule, KnowledgeEntry, Order, Ticket, TicketReply,
                          Conversation, Message, ApiKey)]
    sorgular.append(db.session.query(OrderStatusHistory)
                    .filter(OrderStatusHistory.order_id.in_(siparisler)))
    return [[{s.name: getattr(k, s.name) for s in k.__table__.columns}
             for k in sorgu.order_by("id")] for sorgu in sorgular]


@pytest.mark.parametrize("saldiran,hedef", YONLER, ids=lambda ad: ad)
@pytest.mark.parametrize("uc,yontem,adres,model,form", ISTEKLER,
                         ids=[f"{u}-{y}" for u, y, *_ in ISTEKLER])
def test_sahip_diger_isletmenin_kaydina_ulasamaz(app, demo, saldiran, hedef, uc, yontem,
                                                adres, model, form):
    kimlik = _ilk_kayit(model, demo[hedef])
    once = _isletme_verisi(demo[hedef])
    client = _giris(app, saldiran)
    url = adres.format(id=kimlik)
    cevap = client.get(url) if yontem == "GET" else client.post(url, data=form)
    assert cevap.status_code == 404, (uc, yontem, cevap.status_code)
    assert _isletme_verisi(demo[hedef]) == once


# Liste sayfası -> (model, kayda giden bağlantı)
LISTELER = [
    ("/owner/products", Product, "/owner/products/{id}/edit"),
    ("/owner/pricing", PricingRule, "/owner/pricing/{id}/edit"),
    ("/owner/knowledge", KnowledgeEntry, "/owner/knowledge/{id}/edit"),
    ("/owner/orders", Order, "/owner/orders/{id}"),
    ("/owner/tickets", Ticket, "/owner/tickets/{id}"),
    ("/owner/conversations", Conversation, "/owner/conversations/{id}"),
]


@pytest.mark.parametrize("saldiran,hedef", YONLER, ids=lambda ad: ad)
@pytest.mark.parametrize("liste,model,baglanti", LISTELER, ids=[l for l, *_ in LISTELER])
def test_listede_yalnizca_kendi_kayitlari(app, demo, saldiran, hedef, liste, model, baglanti):
    html = _giris(app, saldiran).get(liste).get_data(as_text=True)

    def baglantilar(isletme_id):
        return {f'href="{baglanti.format(id=i)}"'
                for (i,) in db.session.query(model.id).filter_by(business_id=isletme_id)}

    kendi = baglantilar(demo[saldiran])
    assert kendi and all(b in html for b in kendi), "kendi kayıtları listede olmalı"
    assert not any(b in html for b in baglantilar(demo[hedef]))


def test_her_kimlikli_panel_adresi_sinaniyor(app):
    """Paneldeki kimlik alan her adres ve yöntem ISTEKLER'de olmalı."""
    adresler = {(kural.endpoint, yontem)
                for kural in app.url_map.iter_rules()
                if kural.rule.startswith("/owner") and kural.arguments
                for yontem in kural.methods - {"HEAD", "OPTIONS"}}
    sinanan = {(uc, yontem) for uc, yontem, *_ in ISTEKLER}
    assert adresler - sinanan == set(), "izolasyon testi eksik"
    assert sinanan - adresler == set(), "ISTEKLER'de olmayan adres var"
