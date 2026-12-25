"""İşletmenin API anahtarları ve bu anahtarlarla gelen istekler."""
from ..extensions import db
from .base import CreatedAtMixin


class ApiKey(CreatedAtMixin, db.Model):
    """Dış sitelerin anahtarı. Düz hâli saklanmaz; yalnızca özeti ve tanımaya yarayan baş kısmı."""

    __tablename__ = "api_keys"
    __table_args__ = (
        db.UniqueConstraint("id", "business_id", name="uq_api_keys_id_business"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    name = db.Column(db.String(60), nullable=False)
    prefix = db.Column(db.String(12), nullable=False)
    key_hash = db.Column(db.String(64), nullable=False, unique=True)
    revoked_at = db.Column(db.DateTime)


class ApiRequest(CreatedAtMixin, db.Model):
    """Bir API isteğinin kullanımı. Soru ve cevap metni tutulmaz."""

    __tablename__ = "api_requests"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["api_key_id", "business_id"], ["api_keys.id", "api_keys.business_id"],
            name="fk_api_requests_key",
        ),
        db.Index("ix_api_requests_key_created", "api_key_id", "created_at"),
        db.Index("ix_api_requests_business_created", "business_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False)
    api_key_id = db.Column(db.Integer, nullable=False)
    input_tokens = db.Column(db.Integer, nullable=False, default=0)
    output_tokens = db.Column(db.Integer, nullable=False, default=0)
