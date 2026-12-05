from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from .base import CreatedAtMixin

ROLE_OWNER = "owner"
ROLE_CUSTOMER = "customer"
ROLES = (ROLE_OWNER, ROLE_CUSTOMER)


class User(UserMixin, CreatedAtMixin, db.Model):
    """Sistem genelinde ortak kimlik. business_id yok: bkz. docs/db-schema.md."""

    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('owner', 'customer')", name="ck_users_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), nullable=False, unique=True)
    email = db.Column(db.String(254))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)

    business = db.relationship("Business", back_populates="owner", uselist=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_owner(self):
        return self.role == ROLE_OWNER

    @property
    def is_customer(self):
        return self.role == ROLE_CUSTOMER

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"
