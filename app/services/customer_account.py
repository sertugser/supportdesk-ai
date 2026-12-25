"""Müşterinin kendi kayıtları (SD-08/B): /me/orders, /me/chats ve /me/tickets.

Bir müşteri birden fazla işletmeyle çalışabilir; bu sayfalar müşterinin tüm
işletmelerdeki kendi siparişlerini ve konuşmalarını gösterir. Filtre her zaman
customer_id'dir ve oturumdan gelir (current_user.id). Başkasının kaydı için
"yok" ile aynı sonuç (None) döner.
"""
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from ..extensions import db
from ..models import Business, Conversation, Message, Order, Ticket
from ._scope import require_id


def list_orders(*, customer_id):
    """Müşterinin tüm siparişleri, en yeni önce (işletme bilgisiyle)."""
    customer_id = require_id(customer_id, "customer_id")
    return (
        db.session.query(Order)
        .options(joinedload(Order.business))
        .filter(Order.customer_id == customer_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )


def list_businesses(*, customer_id):
    """Müşterinin daha önce sipariş verdiği ya da yazdığı işletmeler, ada göre."""
    customer_id = require_id(customer_id, "customer_id")
    kimlikler = (db.session.query(Order.business_id).filter(Order.customer_id == customer_id)
                 .union(db.session.query(Conversation.business_id)
                        .filter(Conversation.customer_id == customer_id)))
    return (db.session.query(Business).filter(Business.id.in_([k for (k,) in kimlikler]))
            .order_by(Business.name).all())


def get_order(*, customer_id, order_id):
    """Müşterinin siparişi; başkasınınsa None."""
    customer_id = require_id(customer_id, "customer_id")
    order_id = require_id(order_id, "order_id")
    return (
        db.session.query(Order)
        .filter(Order.id == order_id, Order.customer_id == customer_id)
        .one_or_none()
    )


def list_conversations(*, customer_id):
    """Müşterinin konuşmaları ve son mesaj zamanı, son etkinliğe göre yeniden eskiye.

    [(konuşma, son_mesaj_zamanı)] döner.
    """
    customer_id = require_id(customer_id, "customer_id")
    son = (
        db.session.query(Message.conversation_id, func.max(Message.created_at).label("son"))
        .group_by(Message.conversation_id)
        .subquery()
    )
    return (
        db.session.query(Conversation, son.c.son)
        .options(joinedload(Conversation.business))
        .outerjoin(son, son.c.conversation_id == Conversation.id)
        .filter(Conversation.customer_id == customer_id)
        .order_by(func.coalesce(son.c.son, Conversation.created_at).desc(), Conversation.id.desc())
        .all()
    )


def get_conversation(*, customer_id, conversation_id):
    """Müşterinin konuşması; başkasınınsa None."""
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    return (
        db.session.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_id == customer_id)
        .one_or_none()
    )


def list_tickets(*, customer_id):
    """Müşterinin destek kayıtları ve işletmelerin yanıtları, en yeni önce."""
    customer_id = require_id(customer_id, "customer_id")
    return (
        db.session.query(Ticket)
        .options(joinedload(Ticket.business), selectinload(Ticket.replies))
        .filter(Ticket.customer_id == customer_id)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .all()
    )


def visible_messages(conversation):
    """Müşterinin göreceği mesajlar: kendi yazdıkları ve asistanın cevapları.

    Araç istekleri ve araç sonuçları (tool_name dolu satırlar) iç ayrıntıdır;
    işletme paneli bunları ayrıca gösterir (SD-11/B).
    """
    return (
        db.session.query(Message)
        .filter(Message.business_id == conversation.business_id,
                Message.conversation_id == conversation.id,
                Message.role.in_(("user", "assistant")),
                Message.tool_name.is_(None),
                Message.content != "")
        .order_by(Message.id)
        .all()
    )
