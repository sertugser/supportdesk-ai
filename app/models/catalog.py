"""İşletmenin ürünleri, fiyat kuralları ve bilgi girişleri."""
from ..extensions import db
from .base import TimestampMixin

RULE_TYPES = ("fixed", "per_unit", "linear")


class Product(TimestampMixin, db.Model):
    __tablename__ = "products"
    __table_args__ = (
        db.UniqueConstraint("id", "business_id", name="uq_products_id_business"),
        db.CheckConstraint("unit_price_kurus >= 0", name="ck_products_price"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    unit_price_kurus = db.Column(db.Integer, nullable=False, default=0)
    unit_label = db.Column(db.String(30), nullable=False, default="adet")
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    business = db.relationship("Business", back_populates="products")


class PricingRule(TimestampMixin, db.Model):
    """Fiyat kuralı (SD-07/A). parameters: [{"name", "unit", "coefficient_kurus"}]."""

    __tablename__ = "pricing_rules"
    __table_args__ = (
        db.UniqueConstraint("business_id", "name", name="uq_pricing_rules_business_name"),
        db.CheckConstraint("rule_type IN ('fixed', 'per_unit', 'linear')", name="ck_pricing_rules_type"),
        db.CheckConstraint(
            "base_kurus >= 0 AND min_kurus >= 0 AND rounding_kurus >= 0",
            name="ck_pricing_rules_amounts",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    rule_type = db.Column(db.String(20), nullable=False)
    base_kurus = db.Column(db.Integer, nullable=False, default=0)
    parameters = db.Column(db.JSON, nullable=False, default=list)
    unit_label = db.Column(db.String(30), nullable=False, default="")
    min_kurus = db.Column(db.Integer, nullable=False, default=0)
    rounding_kurus = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    business = db.relationship("Business", back_populates="pricing_rules")


class KnowledgeEntry(TimestampMixin, db.Model):
    __tablename__ = "knowledge_entries"

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)

    business = db.relationship("Business", back_populates="knowledge_entries")
