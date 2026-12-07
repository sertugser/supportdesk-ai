"""Bilgi kayıtları (SSS, işletme bilgileri) okuma işlemleri (SD-04/A).

Arama (SD-07/B) bu listeyi kullanır; burada yalnızca işletmeye göre filtreleme yapılır.
"""
from ..extensions import db
from ..models import KnowledgeEntry
from ._scope import require_id


def list_entries(*, business_id):
    """İşletmenin bilgi kayıtları, başlığa göre sıralı."""
    business_id = require_id(business_id, "business_id")
    return (
        db.session.query(KnowledgeEntry)
        .filter(KnowledgeEntry.business_id == business_id)
        .order_by(KnowledgeEntry.title, KnowledgeEntry.id)
        .all()
    )


def get_entry(*, business_id, entry_id):
    """Tek bilgi kaydı; başka işletmeninse None."""
    business_id = require_id(business_id, "business_id")
    entry_id = require_id(entry_id, "entry_id")
    return (
        db.session.query(KnowledgeEntry)
        .filter(KnowledgeEntry.business_id == business_id, KnowledgeEntry.id == entry_id)
        .one_or_none()
    )
