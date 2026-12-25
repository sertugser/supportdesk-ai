"""Sipariş okuma işlemleri (SD-04/A).

Müşteri tarafı (ajan aracı, müşteri sayfası) business_id + customer_id ile,
işletme paneli yalnızca business_id ile filtrelenir. Başka işletmenin ya da
müşterinin siparişi için "yok" ile aynı sonuç döner.
"""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import ORDER_STATUSES, ROLE_CUSTOMER, Order, OrderItem, OrderStatusHistory, User
from ..models.base import utcnow
from . import products
from ._scope import require_id

_YENIDEN_ESKIYE = (Order.created_at.desc(), Order.id.desc())


def _normalize_reference(reference_code):
    """Karşılaştırma için: büyük harf, tire ve boşluk yok ("pl 2612-0004" -> "PL26120004")."""
    if not isinstance(reference_code, str):
        return ""
    return "".join(reference_code.upper().replace("-", " ").split())


def _kayitli_kod(kolon):
    """SQL tarafında aynı normalizasyon: büyük harf, tire ve boşluklar atılır."""
    return func.replace(func.replace(func.upper(kolon), "-", ""), " ", "")


def get_customer_order(*, business_id, customer_id, reference_code):
    """Müşterinin bu işletmedeki siparişini referans koduyla bulur; yoksa None."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    code = _normalize_reference(reference_code)
    if not code:
        return None
    # Kayıtlı kod küçük harfli ya da boşluklu olabilir, müşteri tireleri atlayabilir
    # ("PL26120004"): iki taraf da normalize edilir. UNIQUE kısıtı harf duyarlı
    # olduğundan "A-1" ve "a-1" birlikte var olabilir; o durumda en eski kayıt döner.
    # Filtre yine işletme ve müşteriyle: tiresiz yazım başkasının siparişini açmaz.
    return (
        db.session.query(Order)
        .filter(
            Order.business_id == business_id,
            Order.customer_id == customer_id,
            _kayitli_kod(Order.reference_code) == code,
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


def list_orders(*, business_id, status=None):
    """İşletmenin siparişleri (istenirse tek durumdakiler), en yeni önce."""
    business_id = require_id(business_id, "business_id")
    sorgu = db.session.query(Order).filter_by(business_id=business_id)
    if status is not None:
        sorgu = sorgu.filter_by(status=status)
    return sorgu.order_by(*_YENIDEN_ESKIYE).all()


def _sonraki_kod(business_id, now):
    """PL-YYAA-NNNN: işletme başına, ay içinde sıralı."""
    on_ek = f"PL-{now:%y%m}-"
    kodlar = (
        db.session.query(Order.reference_code)
        .filter(Order.business_id == business_id, Order.reference_code.like(f"{on_ek}%"))
        .all()
    )
    numaralar = [int(k[len(on_ek):]) for (k,) in kodlar if k[len(on_ek):].isdigit()]
    return f"{on_ek}{max(numaralar, default=0) + 1:04d}"


def _kalemler(business_id, items):
    """Girdi satırlarından OrderItem'lar; başka işletmenin ya da pasif ürün varsa None."""
    sonuc = []
    for girdi in items:
        urun = None
        if girdi.get("product_id") is not None:
            urun = products.get_product(business_id=business_id, product_id=girdi["product_id"])
            if urun is None:
                return None
        fiyat = girdi.get("unit_price_kurus")
        if fiyat is None:
            if urun is None:
                raise ValueError("Katalog dışı kalem için birim fiyat gerekli.")
            fiyat = urun.unit_price_kurus
        sonuc.append(OrderItem(
            business_id=business_id,
            product_id=urun.id if urun else None,
            description=(girdi.get("description") or urun.name)[:200],
            quantity=girdi["quantity"],
            unit_price_kurus=fiyat,
            line_total_kurus=fiyat * girdi["quantity"],
        ))
    return sonuc


def create_order(*, business_id, customer_id, items, estimated_delivery=None, now=None,
                 before_commit=None):
    """Sipariş açar. Müşteri ya da ürün geçersizse hiçbir şey yazmaz, None döner.

    before_commit(siparis): siparişle aynı işlemde yapılacak yazma. False dönerse
    sipariş de geri alınır ve None döner (services/chat_orders.py).
    """
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    if not items:
        raise ValueError("Sipariş en az bir kalem içermeli.")
    musteri = db.session.get(User, customer_id)
    if musteri is None or musteri.role != ROLE_CUSTOMER:
        return None
    # Aynı anda iki sipariş aynı kodu alırsa UNIQUE ihlali olur: yeniden denenir.
    for deneme in range(3):
        kalemler = _kalemler(business_id, items)
        if kalemler is None:
            return None
        siparis = Order(
            business_id=business_id, customer_id=customer_id, status="preparing",
            reference_code=_sonraki_kod(business_id, now or utcnow()),
            total_kurus=sum(k.line_total_kurus for k in kalemler),
            estimated_delivery=estimated_delivery,
        )
        siparis.items = kalemler
        siparis.status_history = [OrderStatusHistory(business_id=business_id,
                                                     status="preparing")]
        db.session.add(siparis)
        try:
            db.session.flush()
            if before_commit is not None and not before_commit(siparis):
                db.session.rollback()
                return None
            db.session.commit()
            return siparis
        except IntegrityError:
            db.session.rollback()
            if deneme == 2:
                raise


def cancel_customer_order(*, business_id, customer_id, reference_code, before_commit=None):
    """Müşteri kendi siparişini iptal eder; yalnızca "Hazırlanıyor" iken. Olmazsa None.

    Koşul UPDATE'in içindedir: işletme o anda siparişi baskıya aldıysa iptal olmaz.
    before_commit create_order'daki gibidir.
    """
    siparis = get_customer_order(business_id=business_id, customer_id=customer_id,
                                 reference_code=reference_code)
    if siparis is None:
        return None
    degisen = (db.session.query(Order)
               .filter_by(id=siparis.id, status="preparing")
               .update({Order.status: "cancelled", Order.updated_at: utcnow()},
                       synchronize_session=False))
    if degisen != 1:
        db.session.rollback()
        return None
    db.session.refresh(siparis)
    siparis.status_history.append(OrderStatusHistory(
        business_id=siparis.business_id, status="cancelled", note="Müşteri sohbetten iptal etti"))
    db.session.flush()
    if before_commit is not None and not before_commit(siparis):
        db.session.rollback()
        return None
    db.session.commit()
    return siparis


def update_order_status(*, business_id, order_id, status, note=""):
    """Durumu değiştirip geçmişe yazar; başka işletmenin siparişiyse None.

    Durum aynıysa hiçbir şey yazılmaz.
    """
    if status not in ORDER_STATUSES:
        raise ValueError(f"Geçersiz sipariş durumu: {status!r}")
    siparis = get_order(business_id=business_id, order_id=order_id)
    if siparis is None or siparis.status == status:
        return siparis
    siparis.status = status
    siparis.status_history.append(
        OrderStatusHistory(business_id=siparis.business_id, status=status, note=note))
    db.session.commit()
    return siparis
