"""Sohbette cevabın altındaki kartlar: asistanın bu turda araçtan aldığı gerçek veri.

Ajan her araç sonucunu messages tablosuna yazar (role="tool", tool_result).
Sohbet API'si cevapla birlikte bu turun kartlarını da döndürür; müşteri fiyatın
hesap adımlarını, siparişin hangi aşamada olduğunu ya da açılan destek kaydını
modelin cümlesinden bağımsız olarak görür. Kart yalnızca başarılı araç
sonucundan çıkar; model ne yazarsa yazsın karttaki bilgi araçtandır.

Tur: konuşmadaki son müşteri mesajından sonraki araç adımları.
"""
from datetime import date

from ..extensions import db
from ..models import Conversation, Message
from ..models.order import ORDER_STATUSES
from ._scope import require_id

EN_COK_KART = 4
# Sipariş şeridindeki sıra; iptal şeritte gösterilmez, ayrı etiketle çıkar.
_ASAMALAR = ("preparing", "printing", "shipped", "delivered")
_TOPLAM_ADIMI = "Tahmini toplam:"


def _tarih(deger):
    try:
        return date.fromisoformat(deger).strftime("%d.%m.%Y") if deger else None
    except (TypeError, ValueError):
        return None


def _siparis_karti(veri):
    durum = veri.get("status")
    return {
        "type": "order",
        "reference_code": veri.get("reference_code", ""),
        "status": durum,
        "status_label": veri.get("status_label", ""),
        "estimated_delivery": _tarih(veri.get("estimated_delivery")),
        "total": veri.get("total", ""),
        "stages": [{"key": a, "label": ORDER_STATUSES[a]} for a in _ASAMALAR],
        "cancelled": durum == "cancelled",
    }


def _fiyat_karti(veri):
    if veri.get("status") != "estimated":
        return None  # eksik bilgi ya da kural seçimi: model müşteriye sorar
    adimlar = [a for a in veri.get("steps") or [] if not str(a).startswith(_TOPLAM_ADIMI)]
    return {"type": "price", "rule": veri.get("rule", ""),
            "total": veri.get("estimated_total", ""), "steps": [str(a) for a in adimlar]}


def _kayit_karti(veri):
    return {"type": "ticket", "reference_code": veri.get("reference_code", ""),
            "created": bool(veri.get("created"))}


def _bilgi_karti(veri):
    sonuclar = veri.get("results") or []
    if not veri.get("found") or not sonuclar:
        return None
    return {"type": "knowledge", "title": sonuclar[0].get("title", "")}


_KARTLAR = {
    "get_order_status": _siparis_karti,
    "estimate_price": _fiyat_karti,
    "create_ticket": _kayit_karti,
    "search_knowledge": _bilgi_karti,
}


def _kart(arac, sonuc):
    if not isinstance(sonuc, dict) or not sonuc.get("ok") or not isinstance(sonuc.get("data"), dict):
        return None
    olustur = _KARTLAR.get(arac)
    return olustur(sonuc["data"]) if olustur else None


def latest_turn_cards(*, business_id, customer_id, conversation_id):
    """Konuşmanın son turundaki araç sonuçlarından kartlar (en fazla EN_COK_KART).

    Konuşma bu işletmenin ve bu müşterinin değilse boş liste döner.
    """
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    sahibi = db.session.query(Conversation.id).filter_by(
        id=conversation_id, business_id=business_id, customer_id=customer_id).first()
    if sahibi is None:
        return []
    adimlar = db.session.query(Message).filter_by(
        business_id=business_id, conversation_id=conversation_id)
    son_soru = (adimlar.filter(Message.role == "user")
                .order_by(Message.id.desc()).with_entities(Message.id).first())
    if son_soru is None:
        return []
    araclar = (adimlar.filter(Message.role == "tool", Message.id > son_soru.id)
               .order_by(Message.id).all())
    kartlar, gorulen = [], set()
    for adim in araclar:
        kart = _kart(adim.tool_name, adim.tool_result)
        if kart is None:
            continue
        anahtar = repr(sorted(kart.items()))
        if anahtar in gorulen:  # aynı sonuç iki kez gelirse tek kart
            continue
        gorulen.add(anahtar)
        kartlar.append(kart)
    return kartlar[:EN_COK_KART]
