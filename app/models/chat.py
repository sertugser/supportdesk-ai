"""Konuşmalar, mesajlar (ajan adımları), destek kayıtları ve geri bildirim."""
from ..extensions import db
from .base import CreatedAtMixin, TimestampMixin

MESSAGE_ROLES = ("user", "assistant", "tool")
TICKET_STATUSES = {"open": "Açık", "in_progress": "İşlemde", "closed": "Kapalı"}
TICKET_PRIORITIES = {"low": "Düşük", "normal": "Normal", "high": "Yüksek"}


class Conversation(TimestampMixin, db.Model):
    __tablename__ = "conversations"
    __table_args__ = (
        db.UniqueConstraint("id", "business_id", name="uq_conversations_id_business"),
        db.Index("ix_conversations_business_customer", "business_id", "customer_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False, default="")

    business = db.relationship("Business")
    customer = db.relationship("User")
    messages = db.relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.id"
    )
    ticket = db.relationship("Ticket", back_populates="conversation", uselist=False)


class Message(CreatedAtMixin, db.Model):
    """Ajan döngüsünün bir adımı: müşteri mesajı, model çıktısı/araç isteği ya da araç sonucu."""

    __tablename__ = "messages"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["conversation_id", "business_id"], ["conversations.id", "conversations.business_id"],
            name="fk_messages_conversation",
        ),
        db.UniqueConstraint("id", "business_id", name="uq_messages_id_business"),
        db.Index("ix_messages_business_created", "business_id", "created_at"),
        db.CheckConstraint("role IN ('user', 'assistant', 'tool')", name="ck_messages_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False)
    conversation_id = db.Column(db.Integer, nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False, default="")
    tool_name = db.Column(db.String(50))
    tool_args = db.Column(db.JSON)
    tool_result = db.Column(db.JSON)
    duration_ms = db.Column(db.Integer)
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    prompt_version = db.Column(db.String(30))

    conversation = db.relationship("Conversation", back_populates="messages")
    feedback = db.relationship("Feedback", back_populates="message", uselist=False)


class Ticket(TimestampMixin, db.Model):
    __tablename__ = "tickets"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["conversation_id", "business_id"], ["conversations.id", "conversations.business_id"],
            name="fk_tickets_conversation",
        ),
        db.UniqueConstraint("business_id", "reference_code", name="uq_tickets_business_ref"),
        db.CheckConstraint("status IN ('open', 'in_progress', 'closed')", name="ck_tickets_status"),
        db.CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_tickets_priority"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    # Aynı konuşmada ikinci kayıt açılmaz (SD-06/B).
    conversation_id = db.Column(db.Integer, unique=True)
    reference_code = db.Column(db.String(30), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    summary = db.Column(db.Text, nullable=False, default="")
    priority = db.Column(db.String(20), nullable=False, default="normal")
    status = db.Column(db.String(20), nullable=False, default="open")
    owner_note = db.Column(db.Text, nullable=False, default="")

    business = db.relationship("Business", viewonly=True)
    customer = db.relationship("User")
    conversation = db.relationship("Conversation", back_populates="ticket")
    replies = db.relationship("TicketReply", back_populates="ticket",
                              cascade="all, delete-orphan", order_by="TicketReply.id")


class TicketReply(CreatedAtMixin, db.Model):
    """İşletme sahibinin destek kaydına yazdığı, müşterinin gördüğü yanıt."""

    __tablename__ = "ticket_replies"

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)

    ticket = db.relationship("Ticket", back_populates="replies")


class Feedback(TimestampMixin, db.Model):
    __tablename__ = "feedback"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["message_id", "business_id"], ["messages.id", "messages.business_id"],
            name="fk_feedback_message",
        ),
        db.CheckConstraint("rating IN (1, -1)", name="ck_feedback_rating"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    # Mesaj başına tek oy; tekrar oy verilirse güncellenir (SD-11/C).
    message_id = db.Column(db.Integer, nullable=False, unique=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)

    message = db.relationship("Message", back_populates="feedback")
