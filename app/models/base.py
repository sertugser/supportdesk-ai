"""Modellerin ortak parçaları."""
from datetime import datetime, timezone

from ..extensions import db


def utcnow():
    """Saat dilimi bilgisi olmadan UTC zaman (SQLite naive datetime saklar)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CreatedAtMixin:
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class TimestampMixin(CreatedAtMixin):
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
