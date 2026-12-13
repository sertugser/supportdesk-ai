"""Günlük kullanım sayaçları (SD-12/B), messages tablosundan.

Sohbet API'si (SD-04/B) ajanı çağırmadan önce message_limit_reached ile
müşterinin, token_usage_today ile işletmenin durumuna bakar. "Gün" Türkiye
saatine göre gece yarısında başlar.
"""
from datetime import timedelta

from sqlalchemy import func

from ..extensions import db
from ..models import Conversation, Message
from ..models.base import utcnow
from ._scope import require_id

# Türkiye 2016'dan beri yıl boyu UTC+3.
_TR_FARKI = timedelta(hours=3)


def _gun_baslangici(now):
    """Türkiye'de içinde bulunulan günün başı, veritabanındaki gibi naive UTC."""
    yerel = (now or utcnow()) + _TR_FARKI
    return yerel.replace(hour=0, minute=0, second=0, microsecond=0) - _TR_FARKI


def count_customer_messages_today(*, business_id, customer_id, now=None):
    """Müşterinin bu işletmede bugün sorduğu soru sayısı."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    return (
        db.session.query(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .filter(
            Message.business_id == business_id,
            Conversation.business_id == business_id,
            Conversation.customer_id == customer_id,
            Message.role == "user",
            Message.created_at >= _gun_baslangici(now),
        )
        .scalar()
    )


def message_limit_reached(*, business_id, customer_id, limit, now=None):
    """Müşteri bugünkü soru hakkını doldurduysa True."""
    return count_customer_messages_today(
        business_id=business_id, customer_id=customer_id, now=now
    ) >= limit


def token_usage_today(*, business_id, limit, warn_ratio, now=None):
    """İşletmenin bugünkü token toplamı ve eşik durumu."""
    business_id = require_id(business_id, "business_id")
    used = (
        db.session.query(
            func.coalesce(func.sum(
                func.coalesce(Message.input_tokens, 0) + func.coalesce(Message.output_tokens, 0)
            ), 0)
        )
        .filter(Message.business_id == business_id, Message.created_at >= _gun_baslangici(now))
        .scalar()
    )
    return {
        "used": used,
        "limit": limit,
        "warning": used >= limit * warn_ratio,
        "exceeded": used >= limit,
    }
