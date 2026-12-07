"""Destek kaydı (ticket) işlemleri (SD-04/A).

Ajanın "kayıt aç" aracı open_or_update_ticket'i kullanır: konuşma bu işletmeye
ve bu müşteriye ait değilse hiçbir şey yazılmaz. Bir konuşmada en fazla bir
kayıt olur; tekrar çağrı aynı kaydı günceller.
"""
from ..extensions import db
from ..models import TICKET_PRIORITIES, Conversation, Ticket
from ._scope import require_id

_KOD_ON_EKI = "DK-"
_KONU_UZUNLUK = 200
_ONCELIK_SIRASI = {"low": 0, "normal": 1, "high": 2}


def _sonraki_kod(business_id):
    """İşletmenin en büyük kayıt numarası + 1 (metin sıralaması 9999'u geçince bozulur, sayıya çevrilir)."""
    kodlar = (
        db.session.query(Ticket.reference_code)
        .filter(Ticket.business_id == business_id, Ticket.reference_code.like(f"{_KOD_ON_EKI}%"))
        .all()
    )
    numaralar = [int(k[len(_KOD_ON_EKI):]) for (k,) in kodlar if k[len(_KOD_ON_EKI):].isdigit()]
    return f"{_KOD_ON_EKI}{max(numaralar, default=0) + 1:04d}"


def open_or_update_ticket(*, business_id, customer_id, conversation_id, subject, summary,
                          priority="normal"):
    """Konuşmanın kaydını açar ya da günceller; (kayıt, yeni_mi) döner.

    Konuşma bu işletme ve müşteriyle eşleşmezse (None, False) döner.
    """
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Kayıt konusu boş olamaz.")
    if not isinstance(priority, str) or priority not in TICKET_PRIORITIES:
        raise ValueError(f"Geçersiz öncelik: {priority!r}")
    subject = subject.strip()[:_KONU_UZUNLUK]
    summary = summary if isinstance(summary, str) else ""

    konusma = (
        db.session.query(Conversation)
        .filter_by(id=conversation_id, business_id=business_id, customer_id=customer_id)
        .one_or_none()
    )
    if konusma is None:
        return None, False

    kayit = (
        db.session.query(Ticket)
        .filter_by(conversation_id=konusma.id, business_id=business_id)
        .one_or_none()
    )
    if kayit is None:
        kayit = Ticket(
            business_id=business_id,
            customer_id=customer_id,
            conversation_id=konusma.id,
            reference_code=_sonraki_kod(business_id),
            subject=subject,
            summary=summary,
            priority=priority,
            status="open",
        )
        db.session.add(kayit)
        db.session.commit()
        return kayit, True

    kayit.subject = subject
    kayit.summary = summary
    if _ONCELIK_SIRASI[priority] > _ONCELIK_SIRASI[kayit.priority]:
        kayit.priority = priority
    if kayit.status == "closed":
        kayit.status = "open"
    db.session.commit()
    return kayit, False


def list_tickets(*, business_id):
    """İşletmenin kayıtları, en yeni önce."""
    business_id = require_id(business_id, "business_id")
    return (
        db.session.query(Ticket)
        .filter(Ticket.business_id == business_id)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .all()
    )


def get_ticket(*, business_id, ticket_id):
    """Tek kayıt; başka işletmeninse None."""
    business_id = require_id(business_id, "business_id")
    ticket_id = require_id(ticket_id, "ticket_id")
    return db.session.query(Ticket).filter_by(id=ticket_id, business_id=business_id).one_or_none()
