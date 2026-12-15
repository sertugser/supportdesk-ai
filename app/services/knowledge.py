"""Bilgi kayıtları (SSS, işletme bilgileri): okuma (SD-04/A) ve panelden yönetim (SD-10/A).

Arama (SD-07/B) list_entries'i kullanır; panelde eklenen kayıt bir sonraki
aramada hemen bulunur (önbellek yok). Başka işletmenin kaydı "yok" sayılır.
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


BASLIK_UZUNLUK = 200
ICERIK_UZUNLUK = 2000


def _temizle(title, content):
    title, content = (title or "").strip(), (content or "").strip()
    if not title or not content:
        raise ValueError("Başlık ve içerik boş olamaz.")
    if len(title) > BASLIK_UZUNLUK or len(content) > ICERIK_UZUNLUK:
        raise ValueError("Başlık ya da içerik çok uzun.")
    return title, content


def create_entry(*, business_id, title, content):
    """İşletmeye yeni bilgi kaydı ekler."""
    business_id = require_id(business_id, "business_id")
    title, content = _temizle(title, content)
    kayit = KnowledgeEntry(business_id=business_id, title=title, content=content)
    db.session.add(kayit)
    db.session.commit()
    return kayit


def update_entry(*, business_id, entry_id, title, content):
    """Kaydı günceller; başka işletmeninse hiçbir şey yazmaz, None döner."""
    title, content = _temizle(title, content)
    kayit = get_entry(business_id=business_id, entry_id=entry_id)
    if kayit is None:
        return None
    kayit.title, kayit.content = title, content
    db.session.commit()
    return kayit


def delete_entry(*, business_id, entry_id):
    """Kaydı siler; silindiyse True, başka işletmenin ya da yoksa False."""
    kayit = get_entry(business_id=business_id, entry_id=entry_id)
    if kayit is None:
        return False
    db.session.delete(kayit)
    db.session.commit()
    return True
