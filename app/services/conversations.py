"""Konuşma ve mesaj işlemleri (SD-04/B).

Bir konuşma tek bir işletme ve müşteriye aittir; başkasınınki "yok" sayılır.
"""
from ..extensions import db
from ..models import Conversation, Message
from ._scope import require_id

_BASLIK_UZUNLUK = 200


def get_conversation(*, business_id, customer_id, conversation_id):
    """Müşterinin bu işletmedeki konuşması; değilse None."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    return (
        db.session.query(Conversation)
        .filter_by(id=conversation_id, business_id=business_id, customer_id=customer_id)
        .one_or_none()
    )


def add_user_message(*, business_id, customer_id, text, conversation_id=None):
    """Müşteri mesajını kaydeder; konuşmayı döndürür.

    conversation_id verilmezse yeni konuşma açılır. Verilen konuşma bu işletme
    ve müşteriye ait değilse hiçbir şey yazılmaz, None döner.
    """
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    if conversation_id is None:
        konusma = Conversation(business_id=business_id, customer_id=customer_id,
                               title=text[:_BASLIK_UZUNLUK])
        db.session.add(konusma)
        db.session.flush()
    else:
        konusma = get_conversation(business_id=business_id, customer_id=customer_id,
                                   conversation_id=conversation_id)
        if konusma is None:
            return None
    db.session.add(Message(business_id=business_id, conversation_id=konusma.id,
                           role="user", content=text))
    db.session.commit()
    return konusma


def history(*, business_id, customer_id, conversation_id, limit):
    """Konuşmanın son `limit` mesajı, eskiden yeniye; yetkisizse boş liste."""
    konusma = get_conversation(business_id=business_id, customer_id=customer_id,
                               conversation_id=conversation_id)
    if konusma is None:
        return []
    son = (
        db.session.query(Message)
        .filter(Message.business_id == konusma.business_id,
                Message.conversation_id == konusma.id)
        .order_by(Message.id.desc())
        .limit(limit)
        .all()
    )
    return son[::-1]
