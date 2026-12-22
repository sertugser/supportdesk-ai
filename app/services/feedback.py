"""Asistan cevaplarına müşteri geri bildirimi: faydalı / faydalı değil (SD-11/C).

Bir cevaba müşteri başına tek oy vardır; tekrar oy verilirse güncellenir.
Oy yalnızca müşterinin kendi konuşmasındaki, müşteriye gösterilmiş asistan
cevabına verilebilir (araç adımları ve düzeltilip gönderilmeyen cevaplar değil).
"""
from ..extensions import db
from ..models import Conversation, Feedback, Message
from ._scope import require_id

OYLAR = (1, -1)
LISTE_SINIRI = 100


def _cevap_sorgusu(business_id, customer_id):
    return (db.session.query(Message)
            .join(Conversation, (Conversation.id == Message.conversation_id)
                  & (Conversation.business_id == Message.business_id))
            .filter(Message.business_id == business_id,
                    Conversation.customer_id == customer_id,
                    Message.role == "assistant", Message.tool_name.is_(None),
                    Message.content != ""))


def _gosterilen_cevap_mi(mesaj):
    """Aynı turda bu cevaptan sonra başka asistan metni varsa bu cevap düzeltilmiştir."""
    sonraki = (db.session.query(Message)
               .filter(Message.business_id == mesaj.business_id,
                       Message.conversation_id == mesaj.conversation_id,
                       Message.id > mesaj.id)
               .order_by(Message.id).all())
    for m in sonraki:
        if m.role == "user":
            return True
        if m.role == "assistant" and not m.tool_name and m.content:
            return False
    return True


def rate_message(*, business_id, customer_id, message_id, rating):
    """Oyu kaydeder ya da günceller; mesaj uygun değilse None."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    message_id = require_id(message_id, "message_id")
    if rating not in OYLAR or isinstance(rating, bool):
        raise ValueError("rating 1 ya da -1 olmalı")
    mesaj = _cevap_sorgusu(business_id, customer_id).filter(Message.id == message_id).one_or_none()
    if mesaj is None or not _gosterilen_cevap_mi(mesaj):
        return None
    oy = db.session.query(Feedback).filter_by(business_id=business_id,
                                              message_id=mesaj.id).one_or_none()
    if oy is None:
        oy = Feedback(business_id=business_id, message_id=mesaj.id, customer_id=customer_id,
                      rating=rating)
        db.session.add(oy)
    else:
        oy.rating = rating
    db.session.commit()
    return oy


def latest_answer_id(*, business_id, customer_id, conversation_id):
    """Konuşmada müşteriye giden son cevabın kimliği (sohbet API'si döndürür)."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    mesaj = (_cevap_sorgusu(business_id, customer_id)
             .filter(Message.conversation_id == conversation_id)
             .order_by(Message.id.desc()).first())
    return mesaj.id if mesaj else None


def list_negative(*, business_id, limit=LISTE_SINIRI):
    """Beğenilmeyen (faydalı değil) cevaplar, yeniden eskiye: [{oy, cevap, soru, konusma}]."""
    business_id = require_id(business_id, "business_id")
    oylar = (db.session.query(Feedback)
             .filter(Feedback.business_id == business_id, Feedback.rating == -1)
             .order_by(Feedback.updated_at.desc(), Feedback.id.desc()).limit(limit).all())
    satirlar = []
    for oy in oylar:
        cevap = oy.message
        soru = (db.session.query(Message)
                .filter(Message.business_id == business_id,
                        Message.conversation_id == cevap.conversation_id,
                        Message.role == "user", Message.id < cevap.id)
                .order_by(Message.id.desc()).first())
        satirlar.append({"oy": oy, "cevap": cevap, "soru": soru,
                         "konusma_id": cevap.conversation_id})
    return satirlar


def counts(*, business_id):
    """{"olumlu": n, "olumsuz": n}"""
    business_id = require_id(business_id, "business_id")
    sayilar = dict(db.session.query(Feedback.rating, db.func.count(Feedback.id))
                   .filter(Feedback.business_id == business_id)
                   .group_by(Feedback.rating).all())
    return {"olumlu": sayilar.get(1, 0), "olumsuz": sayilar.get(-1, 0)}
