"""Siparişler, kalemleri ve durum geçmişi."""
from ..extensions import db
from .base import CreatedAtMixin, TimestampMixin

# Veritabanı kodu -> arayüz metni
ORDER_STATUSES = {
    "preparing": "Hazırlanıyor",
    "printing": "Basılıyor",
    "shipped": "Kargoda",
    "delivered": "Teslim edildi",
    "cancelled": "İptal",
}
_STATUS_CHECK = "status IN ('preparing', 'printing', 'shipped', 'delivered', 'cancelled')"


class Order(TimestampMixin, db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        db.UniqueConstraint("business_id", "reference_code", name="uq_orders_business_ref"),
        db.UniqueConstraint("id", "business_id", name="uq_orders_id_business"),
        db.Index("ix_orders_business_customer", "business_id", "customer_id"),
        db.CheckConstraint(_STATUS_CHECK, name="ck_orders_status"),
        db.CheckConstraint("total_kurus >= 0", name="ck_orders_total"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reference_code = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="preparing")
    total_kurus = db.Column(db.Integer, nullable=False, default=0)
    estimated_delivery = db.Column(db.Date)

    business = db.relationship("Business")
    customer = db.relationship("User")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    status_history = db.relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.id",
    )

    @property
    def status_label(self):
        return ORDER_STATUSES.get(self.status, self.status)


class OrderItem(CreatedAtMixin, db.Model):
    __tablename__ = "order_items"
    __table_args__ = (
        # Kalem yalnızca aynı işletmenin siparişine ve ürününe bağlanabilir.
        db.ForeignKeyConstraint(
            ["order_id", "business_id"], ["orders.id", "orders.business_id"],
            name="fk_order_items_order",
        ),
        db.ForeignKeyConstraint(
            ["product_id", "business_id"], ["products.id", "products.business_id"],
            name="fk_order_items_product",
        ),
        db.CheckConstraint(
            "quantity > 0 AND unit_price_kurus >= 0 AND line_total_kurus >= 0",
            name="ck_order_items_amounts",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    order_id = db.Column(db.Integer, nullable=False, index=True)
    product_id = db.Column(db.Integer)
    description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price_kurus = db.Column(db.Integer, nullable=False, default=0)
    line_total_kurus = db.Column(db.Integer, nullable=False, default=0)

    order = db.relationship("Order", back_populates="items")
    # business_id'yi sipariş ilişkisi doldurur; ürün ilişkisi yalnızca product_id'yi yazar.
    product = db.relationship(
        "Product",
        primaryjoin="and_(OrderItem.product_id == Product.id, "
        "OrderItem.business_id == Product.business_id)",
        foreign_keys="OrderItem.product_id",
    )


class OrderStatusHistory(CreatedAtMixin, db.Model):
    __tablename__ = "order_status_history"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["order_id", "business_id"], ["orders.id", "orders.business_id"],
            name="fk_order_status_history_order",
        ),
        db.CheckConstraint(_STATUS_CHECK, name="ck_order_status_history_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    order_id = db.Column(db.Integer, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(200), nullable=False, default="")

    order = db.relationship("Order", back_populates="status_history")
