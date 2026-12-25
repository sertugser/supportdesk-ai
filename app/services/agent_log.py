"""İşletme paneli: konuşma geçmişi ve ajan adımları (SD-11/B).

Sahip, asistanın her turda ne yaptığını görür: hangi aracı hangi argümanla
çağırdı, araç ne döndürdü, cevap ne kadar sürdü ve kaç token harcandı.

Kişisel veri: araç sonucunun tamamı (data) gösterilmez, yalnızca başarılı mı ve
aracın kısa mesajı. Müşteriye ait sipariş ayrıntıları paneldeki sipariş
sayfasında zaten vardır; burada tekrarlanmaz.
"""
import json
from dataclasses import dataclass, field

from sqlalchemy import func

from ..extensions import db
from ..models import Conversation, Message, Ticket
from ._scope import require_id

ARAC_ADLARI = {
    "get_order_status": "Sipariş durumu",
    "search_knowledge": "Bilgi ve SSS arama",
    "estimate_price": "Fiyat hesaplama",
    "create_ticket": "Destek kaydı",
    "suggest_products": "Ürün önerisi",
    "prepare_order": "Sipariş özeti",
    "cancel_order": "İptal özeti",
    # Müşterinin onay düğmesi (services/chat_orders.py); modelin aracı değil
    "confirm_order": "Müşteri siparişi onayladı",
    "confirm_cancel": "Müşteri iptali onayladı",
    "ticket_draft": "Yanıt taslağı",  # agent/draft.py: işletme sahibinin istediği taslak
}
LISTE_SINIRI = 100
OZET_UZUNLUK = 200


@dataclass
class Tur:
    """Müşterinin bir sorusu ve asistanın o soru için yaptıkları."""

    soru: Message | None
    adimlar: list = field(default_factory=list)  # {"tur": "arac"|"sonuc"|"duzeltilen", ...}
    cevap: Message | None = None
    giris_token: int = 0
    cikis_token: int = 0
    sure_ms: int = 0


def arac_adi(ad):
    return ARAC_ADLARI.get(ad, ad or "")


def list_conversations(*, business_id, limit=LISTE_SINIRI):
    """Son konuşmalar, yeniden eskiye: [{konusma, mesaj, token, araclar, kayit}]."""
    business_id = require_id(business_id, "business_id")
    konusmalar = (db.session.query(Conversation)
                  .filter(Conversation.business_id == business_id)
                  .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
                  .limit(limit).all())
    if not konusmalar:
        return []
    kimlikler = [k.id for k in konusmalar]
    filtre = (Message.business_id == business_id, Message.conversation_id.in_(kimlikler))
    sayilar = dict(db.session.query(Message.conversation_id, func.count(Message.id))
                   .filter(*filtre, Message.role == "user")
                   .group_by(Message.conversation_id).all())
    tokenlar = dict(db.session.query(
        Message.conversation_id,
        func.coalesce(func.sum(Message.input_tokens), 0)
        + func.coalesce(func.sum(Message.output_tokens), 0))
        .filter(*filtre).group_by(Message.conversation_id).all())
    araclar = {}
    for konusma_id, ad in (db.session.query(Message.conversation_id, Message.tool_name)
                           .filter(*filtre, Message.role == "tool").distinct()
                           .order_by(Message.conversation_id, Message.tool_name)):
        araclar.setdefault(konusma_id, []).append(arac_adi(ad))
    kayitli = {k for (k,) in db.session.query(Ticket.conversation_id)
               .filter(Ticket.business_id == business_id,
                       Ticket.conversation_id.in_(kimlikler))}
    return [{"konusma": k, "soru_sayisi": sayilar.get(k.id, 0),
             "token": int(tokenlar.get(k.id, 0)), "araclar": araclar.get(k.id, []),
             "kayit": k.id in kayitli} for k in konusmalar]


def get_conversation(*, business_id, conversation_id):
    """İşletmenin konuşması; başka işletmeninki None."""
    business_id = require_id(business_id, "business_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    return (db.session.query(Conversation)
            .filter_by(id=conversation_id, business_id=business_id).one_or_none())


def _arguman_metni(deger):
    if isinstance(deger, str):
        return deger
    return json.dumps(deger, ensure_ascii=False, default=str)


def _ozet(metin):
    metin = " ".join((metin or "").split())
    return metin if len(metin) <= OZET_UZUNLUK else metin[:OZET_UZUNLUK - 1] + "…"


def conversation_turns(*, business_id, conversation_id):
    """Konuşmanın turları; başka işletmenin konuşması için boş liste."""
    konusma = get_conversation(business_id=business_id, conversation_id=conversation_id)
    if konusma is None:
        return []
    mesajlar = (db.session.query(Message)
                .filter(Message.business_id == konusma.business_id,
                        Message.conversation_id == konusma.id)
                .order_by(Message.id).all())
    turlar = []
    for m in mesajlar:
        if m.role == "user" or not turlar:
            turlar.append(Tur(soru=m if m.role == "user" else None))
            if m.role == "user":
                continue
        tur = turlar[-1]
        tur.giris_token += m.input_tokens or 0
        tur.cikis_token += m.output_tokens or 0
        tur.sure_ms += m.duration_ms or 0
        if m.role == "tool":
            sonuc = m.tool_result if isinstance(m.tool_result, dict) else {}
            tur.adimlar.append({"tur": "sonuc", "ad": arac_adi(m.tool_name),
                                "basarili": bool(sonuc.get("ok")),
                                "ozet": _ozet(sonuc.get("message") or m.content),
                                "sure_ms": m.duration_ms})
        elif m.tool_name:
            tur.adimlar.append({"tur": "arac", "ad": arac_adi(m.tool_name), "kod": m.tool_name,
                                "argumanlar": m.tool_args or {},
                                "arguman_metni": ", ".join(
                                    f"{k}={_arguman_metni(v)}"
                                    for k, v in (m.tool_args or {}).items())})
        elif m.content:
            if tur.cevap is not None:  # düzeltilip müşteriye gönderilmeyen cevap (SD-05)
                tur.adimlar.append({"tur": "duzeltilen", "ozet": _ozet(tur.cevap.content)})
            tur.cevap = m
    return turlar
