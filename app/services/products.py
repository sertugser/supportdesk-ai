"""Ürün okuma işlemleri (SD-04/A).

Pasif ürünler (is_active=False) varsayılan olarak gizlidir: ajan ve müşteri
yalnızca satıştaki ürünleri görür. İşletme paneli include_inactive=True ile
hepsini alır.
"""
from ..extensions import db
from ..models import Product
from ._scope import require_id


def _scoped(business_id, include_inactive):
    query = db.session.query(Product).filter(Product.business_id == business_id)
    if not include_inactive:
        query = query.filter(Product.is_active.is_(True))
    return query


def list_products(*, business_id, include_inactive=False):
    """İşletmenin ürünleri, ada göre sıralı."""
    business_id = require_id(business_id, "business_id")
    return _scoped(business_id, include_inactive).order_by(Product.name, Product.id).all()


def get_product(*, business_id, product_id, include_inactive=False):
    """Tek ürün; başka işletmenin ya da (varsayılanda) pasifse None."""
    business_id = require_id(business_id, "business_id")
    product_id = require_id(product_id, "product_id")
    return _scoped(business_id, include_inactive).filter(Product.id == product_id).one_or_none()
