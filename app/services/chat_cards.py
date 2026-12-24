"""Sohbette cevabın altındaki kartlar: asistanın bu turda araçtan aldığı gerçek veri.

Ajan her araç sonucunu messages tablosuna yazar (role="tool", tool_result).
Sohbet API'si cevapla birlikte bu turun kartlarını da döndürür; müşteri fiyatın
hesap adımlarını, siparişin hangi aşamada olduğunu ya da açılan destek kaydını
modelin cümlesinden bağımsız olarak görür. Kart yalnızca başarılı araç
sonucundan çıkar; model ne yazarsa yazsın karttaki bilgi araçtandır.

Kartın yanında araç satırı da döner: her araç çağrısının adı, izinli birkaç
argümanı, kısa sonucu ve süresi. Yalnızca izinli argümanlar çıkar; kimlik
alanları ve uzun metinler araç satırına girmez.

Tur: bir müşteri mesajı ile sonraki müşteri mesajı arasındaki araç adımları ve
müşterinin gördüğü son asistan cevabı.
"""
from datetime import date

from ..extensions import db
from ..models import Conversation, Message
from ..models.order import ORDER_STATUSES
from ._scope import require_id

EN_COK_KART = 4
EN_COK_ADIM = 8
ARGUMAN_UZUNLUK = 60
OZET_UZUNLUK = 80
# Araç satırında gösterilecek argümanlar (sırayla); kimlik alanları bilerek yok.
IZINLI_ARGUMANLAR = {
    "get_order_status": ("reference_code",),
    "estimate_price": ("rule", "values"),
    "search_knowledge": ("query",),
    "create_ticket": ("subject",),
    "suggest_products": ("max_total_tl", "quantity"),
    "prepare_order": ("rule", "values", "note"),
    "cancel_order": ("reference_code",),
}
# Sipariş şeridindeki sıra; iptal şeritte gösterilmez, ayrı etiketle çıkar.
_ASAMALAR = ("preparing", "printing", "shipped", "delivered")
_TOPLAM_ADIMI = "Tahmini toplam:"


def _tarih(deger):
    try:
        return date.fromisoformat(deger).strftime("%d.%m.%Y") if deger else None
    except (TypeError, ValueError):
        return None


def _siparis_karti(veri):
    if "orders" in veri:
        return None  # kodsuz liste: kart tek siparişin aşamasını gösterir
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


def _taslak_karti(tur, veri):
    """Onay düğmeli kart; draft_id'yi _kart ekler. Onaylandıysa düğme yerine kod görünür."""
    if veri.get("status") not in ("awaiting_confirmation", "confirmed"):
        return None  # eksik bilgi, sipariş seçimi ya da iptal edilemez: model müşteriye söyler
    return {"type": tur, "total": veri.get("total", ""),
            "confirmed": veri["status"] == "confirmed",
            "reference_code": veri.get("order_reference") or veri.get("reference_code") or ""}


def _siparis_taslagi_karti(veri):
    kart = _taslak_karti("order_draft", veri)
    return kart and {**kart, "summary": veri.get("summary", ""), "note": veri.get("note", ""),
                     "steps": [str(a) for a in veri.get("steps") or []
                               if not str(a).startswith(_TOPLAM_ADIMI)]}


def _iptal_taslagi_karti(veri):
    kart = _taslak_karti("cancel_draft", veri)
    return kart and {**kart, "steps": [str(k) for k in veri.get("items") or []]}


_KARTLAR = {
    "prepare_order": _siparis_taslagi_karti,
    "cancel_order": _iptal_taslagi_karti,
    "confirm_order": _siparis_karti,
    "confirm_cancel": _siparis_karti,
    "get_order_status": _siparis_karti,
    "estimate_price": _fiyat_karti,
    "create_ticket": _kayit_karti,
    "search_knowledge": _bilgi_karti,
}


def _kart(adim):
    arac, sonuc = adim.tool_name, adim.tool_result
    if not isinstance(sonuc, dict) or not sonuc.get("ok") or not isinstance(sonuc.get("data"), dict):
        return None
    olustur = _KARTLAR.get(arac)
    kart = olustur(sonuc["data"]) if olustur else None
    if kart is not None and kart["type"].endswith("_draft"):
        kart["draft_id"] = adim.id
    return kart


def _kes(metin, uzunluk):
    return metin if len(metin) <= uzunluk else metin[:uzunluk - 1] + "…"


def _arguman_degeri(deger):
    if isinstance(deger, str):
        return deger
    if isinstance(deger, dict):
        return ", ".join(f"{k}={v}" for k, v in deger.items())
    return str(deger)


def _argumanlar(arac, argumanlar):
    if not isinstance(argumanlar, dict):
        return {}
    return {anahtar: _kes(_arguman_degeri(argumanlar[anahtar]), ARGUMAN_UZUNLUK)
            for anahtar in IZINLI_ARGUMANLAR.get(arac, ()) if anahtar in argumanlar}


def _siparis_ozeti(veri):
    if "orders" in veri:
        sayi = veri.get("total_count")
        return f"{sayi} sipariş bulundu" if sayi else "Kayıtlı sipariş yok"
    return " · ".join(p for p in (veri.get("status_label"), veri.get("total")) if p)


def _fiyat_ozeti(veri, mesaj):
    return str(veri.get("estimated_total", "")) if veri.get("status") == "estimated" else mesaj


def _bilgi_ozeti(veri):
    sonuclar = veri.get("results") or []
    if not veri.get("found") or not sonuclar:
        return "Kayıt bulunamadı"
    return f"{len(sonuclar)} kayıt · “{sonuclar[0].get('title', '')}”"


def _kayit_ozeti(veri):
    return f"{veri.get('reference_code', '')} {'açıldı' if veri.get('created') else 'güncellendi'}"


def _ozet(arac, sonuc):
    if not isinstance(sonuc, dict):
        return ""
    mesaj = str(sonuc.get("message") or "")
    veri = sonuc.get("data")
    if not sonuc.get("ok") or not isinstance(veri, dict):
        return mesaj
    if arac in ("get_order_status", "confirm_order", "confirm_cancel"):
        return _siparis_ozeti(veri)
    if arac == "estimate_price":
        return _fiyat_ozeti(veri, mesaj)
    if arac == "search_knowledge":
        return _bilgi_ozeti(veri)
    if arac == "create_ticket":
        return _kayit_ozeti(veri)
    if arac in ("prepare_order", "cancel_order") and veri.get("total"):
        return f"{veri['total']} · {'onaylandı' if veri.get('status') == 'confirmed' else 'onayınız bekleniyor'}"
    return mesaj


def _adim_satiri(adim):
    sonuc = adim.tool_result
    return {
        "tool": adim.tool_name or "",
        "args": _argumanlar(adim.tool_name, adim.tool_args),
        "summary": _kes(_ozet(adim.tool_name, sonuc), OZET_UZUNLUK),
        "ok": isinstance(sonuc, dict) and bool(sonuc.get("ok")),
        "ms": adim.duration_ms,
    }


def _adim_satirlari(araclar):
    return [_adim_satiri(a) for a in araclar[:EN_COK_ADIM]]


def _tur_kartlari(araclar):
    kartlar, gorulen = [], set()
    for adim in araclar:
        kart = _kart(adim)
        if kart is None:
            continue
        anahtar = repr(sorted(kart.items()))
        if anahtar in gorulen:  # aynı sonuç iki kez gelirse tek kart
            continue
        gorulen.add(anahtar)
        kartlar.append(kart)
    return kartlar[:EN_COK_KART]


def _konusma_mesajlari(business_id, customer_id, conversation_id):
    """Konuşma bu işletmenin ve bu müşterinin değilse None, değilse mesaj sorgusu."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    conversation_id = require_id(conversation_id, "conversation_id")
    sahibi = db.session.query(Conversation.id).filter_by(
        id=conversation_id, business_id=business_id, customer_id=customer_id).first()
    if sahibi is None:
        return None
    return db.session.query(Message).filter_by(
        business_id=business_id, conversation_id=conversation_id)


def _son_tur_araclari(business_id, customer_id, conversation_id):
    adimlar = _konusma_mesajlari(business_id, customer_id, conversation_id)
    if adimlar is None:
        return []
    son_soru = (adimlar.filter(Message.role == "user")
                .order_by(Message.id.desc()).with_entities(Message.id).first())
    if son_soru is None:
        return []
    return adimlar.filter(Message.role == "tool", Message.id > son_soru.id).order_by(Message.id).all()


def latest_turn_cards(*, business_id, customer_id, conversation_id):
    """Konuşmanın son turundaki araç sonuçlarından kartlar (en fazla EN_COK_KART).

    Konuşma bu işletmenin ve bu müşterinin değilse boş liste döner.
    """
    return _tur_kartlari(_son_tur_araclari(business_id, customer_id, conversation_id))


def latest_turn_steps(*, business_id, customer_id, conversation_id):
    """Konuşmanın son turundaki araç adımları (en fazla EN_COK_ADIM), çağrı sırasıyla.

    Konuşma bu işletmenin ve bu müşterinin değilse boş liste döner.
    """
    return _adim_satirlari(_son_tur_araclari(business_id, customer_id, conversation_id))


def conversation_extras(*, business_id, customer_id, conversation_id):
    """Konuşmadaki her turun cevabına bağlı adımlar ve kartlar: {cevap_mesaj_id: {...}}.

    Cevabı olmayan ya da adımı/kartı olmayan tur anahtar olmaz. Konuşma bu
    işletmenin ve bu müşterinin değilse boş sözlük döner.
    """
    mesajlar = _konusma_mesajlari(business_id, customer_id, conversation_id)
    if mesajlar is None:
        return {}
    turlar = []  # her tur: [araç satırları, cevap mesajı ya da None]
    for mesaj in mesajlar.order_by(Message.id).all():
        if mesaj.role == "user":
            turlar.append([[], None])
        elif not turlar:
            continue  # ilk müşteri mesajından önceki satırlar tura ait değil
        elif mesaj.role == "tool":
            turlar[-1][0].append(mesaj)
        elif mesaj.role == "assistant" and mesaj.tool_name is None and mesaj.content:
            turlar[-1][1] = mesaj  # görünen balon; turdaki sonuncusu cevap sayılır
    ekler = {}
    for araclar, cevap in turlar:
        if cevap is None:
            continue
        adimlar, kartlar = _adim_satirlari(araclar), _tur_kartlari(araclar)
        if adimlar or kartlar:
            ekler[cevap.id] = {"steps": adimlar, "cards": kartlar}
    return ekler
