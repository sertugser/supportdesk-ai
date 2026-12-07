"""Sipariş okuma işlemleri (SD-04/A).

Müşteri tarafı (ajan aracı, müşteri sayfası) business_id + customer_id ile,
işletme paneli yalnızca business_id ile filtrelenir. Başka işletmenin ya da
müşterinin siparişi için "yok" ile aynı sonuç döner.
"""
from sqlalchemy import func

from ..extensions import db
from ..models import Order
from ._scope import require_id

_YENIDEN_ESKIYE = (Order.created_at.desc(), Order.id.desc())


def _normalize_reference(reference_code):
    if not isinstance(reference_code, str):
        return ""
    return reference_code.strip().upper()


def get_customer_order(*, business_id, customer_id, reference_code):
    """Müşterinin bu işletmedeki siparişini referans koduyla bulur; yoksa None."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    code = _normalize_reference(reference_code)
    if not code:
        return None
    # Kayıtlı kod küçük harfli ya da boşluklu olabilir: iki taraf da normalize edilir.
    # UNIQUE kısıtı harf duyarlı olduğundan "A-1" ve "a-1" birlikte var olabilir;
    # o durumda hata yerine en eski kayıt döner.
    return (
        db.session.query(Order)
        .filter(
            Order.business_id == business_id,
            Order.customer_id == customer_id,
            func.upper(func.trim(Order.reference_code)) == code,
        )
        .order_by(Order.id)
        .first()
    )


def list_customer_orders(*, business_id, customer_id):
    """Müşterinin bu işletmedeki siparişleri, en yeni önce."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    return (
        db.session.query(Order)
        .filter_by(business_id=business_id, customer_id=customer_id)
        .order_by(*_YENIDEN_ESKIYE)
        .all()
    )


def get_order(*, business_id, order_id):
    """İşletme panelinde tek sipariş; başka işletmeninse None."""
    business_id = require_id(business_id, "business_id")
    order_id = require_id(order_id, "order_id")
    return db.session.query(Order).filter_by(id=order_id, business_id=business_id).one_or_none()


def list_orders(*, business_id):
    """İşletmenin tüm siparişleri, en yeni önce."""
    business_id = require_id(business_id, "business_id")
    return (
        db.session.query(Order)
        .filter_by(business_id=business_id)
        .order_by(*_YENIDEN_ESKIYE)
        .all()
    )
