from ..extensions import db
from .base import TimestampMixin

# Ajan araçlarının adları (SD-06, SD-07). İşletme bunları açıp kapatabilir (SD-11/A).
ALL_TOOLS = ("get_order_status", "create_ticket", "estimate_price", "search_knowledge",
             "suggest_products", "prepare_order", "cancel_order")
TONES = ("formal", "friendly")


def _default_tools():
    return list(ALL_TOOLS)


class Business(TimestampMixin, db.Model):
    """Tenant'ın kendisi. Diğer tablolardaki business_id bu tablonun id'sidir."""

    __tablename__ = "businesses"
    __table_args__ = (
        db.CheckConstraint("tone IN ('formal', 'friendly')", name="ck_businesses_tone"),
    )

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(50), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=False, default="")

    # Ajan ayarları (SD-11/A). Talimata veri bloğu olarak girer (SD-05/B).
    tone = db.Column(db.String(20), nullable=False, default="friendly")
    working_hours = db.Column(db.String(200), nullable=False, default="")
    never_rules = db.Column(db.Text, nullable=False, default="")
    routing_rules = db.Column(db.Text, nullable=False, default="")
    enabled_tools = db.Column(db.JSON, nullable=False, default=_default_tools)

    owner = db.relationship("User", back_populates="business")
    products = db.relationship("Product", back_populates="business")
    pricing_rules = db.relationship("PricingRule", back_populates="business")
    knowledge_entries = db.relationship("KnowledgeEntry", back_populates="business")

    def __repr__(self):
        return f"<Business {self.slug}>"
