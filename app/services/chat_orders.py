"""Sohbetten sipariş ve iptal: müşteri onay düğmesine basmadan hiçbir şey değişmez.

Asistan yalnızca taslak hazırlar (araçlar: prepare_order, cancel_order). Taslak,
aracın messages tablosundaki sonucudur ve müşteriye düğmeli kart olarak gösterilir.
Düğmeye basılınca confirm() çalışır; bu yol modelden geçmez:

- taslak bu müşterinin bu işletmedeki konuşmasında olmalı, yoksa "bulunamadı",
- fiyat yeniden hesaplanır; kartta görünenden farklıysa sipariş açılmaz,
- iptal yalnızca müşterinin kendi "Hazırlanıyor" siparişinde yapılır,
- taslak sipariş kaydıyla aynı işlemde tüketilir: düğmeye iki kez basmak ya da
  isteği yinelemek ikinci sipariş açmaz.

Onay, konuşmaya normal bir tur olarak yazılır (müşteri mesajı, işlem sonucu, cevap):
geçmişte, işletme panelinde ve modele giden konuşma özetinde görünür.
"""
from dataclasses import dataclass

from ..agent.tools import _result, cancel_order, estimate_price, prepare_order
from ..extensions import db
from ..models import ORDER_STATUSES, Business, Conversation, Message
from ..money import tl
from . import orders, pricing
from ._scope import require_id

BEKLIYOR, ONAYLANDI = "awaiting_confirmation", "confirmed"
# Onay adımlarının messages.tool_name değerleri. Modele açık araç değildir (registry'de yok).
SIPARIS_ONAYI, IPTAL_ONAYI = "confirm_order", "confirm_cancel"

_YOK = "Onaylanacak işlem bulunamadı."
_KULLANILDI = "Bu işlem zaten onaylandı."
_KAPALI = "Bu işlem bu işletmede artık sohbetten yapılamıyor."
_FIYAT_DEGISTI = "Fiyat ya da ürün değişmiş. Lütfen siparişinizi yeniden yazın, güncel özeti hazırlayalım."
_IPTAL_EDILEMEZ = "Bu sipariş artık iptal edilemez; hazırlık aşamasını geçmiş ya da zaten iptal edilmiş."


class OnayHatasi(ValueError):
    """Müşteriye gösterilebilir onay hatası; kod HTTP durumudur (404, 409)."""

    def __init__(self, kod, mesaj):
        super().__init__(mesaj)
        self.kod = kod


@dataclass
class Onay:
    conversation: Conversation
    answer: str
    tool: str


def _taslak(business_id, customer_id, draft_id):
    return (db.session.query(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(Message.id == draft_id, Message.business_id == business_id,
                    Message.role == "tool",
                    Message.tool_name.in_((prepare_order.NAME, cancel_order.NAME)),
                    Conversation.business_id == business_id,
                    Conversation.customer_id == customer_id)
            .one_or_none())


def _tuket(taslak_id, sonuc, referans):
    """Taslağı "onaylandı" yapar. Yalnızca hâlâ bekliyorsa True: aynı anda gelen iki
    istekten biri 0 satır günceller. Commit çağıranındır."""
    yeni = {**sonuc, "data": {**sonuc["data"], "status": ONAYLANDI, "order_reference": referans}}
    return db.session.query(Message).filter(
        Message.id == taslak_id,
        Message.tool_result["data"]["status"].as_string() == BEKLIYOR,
    ).update({Message.tool_result: yeni}, synchronize_session=False) == 1


def _tur_yaz(business_id, conversation_id, arac, soru, siparis, cevap):
    veri = {"reference_code": siparis.reference_code, "status": siparis.status,
            "status_label": ORDER_STATUSES[siparis.status], "estimated_delivery": None,
            "total": tl(siparis.total_kurus)}
    ortak = {"business_id": business_id, "conversation_id": conversation_id}
    for alanlar in (
        {"role": "user", "content": soru},
        {"role": "tool", "content": cevap, "tool_name": arac, "tool_result": _result.ok(veri, cevap)},
        {"role": "assistant", "content": cevap},
    ):
        db.session.add(Message(**ortak, **alanlar))
        db.session.flush()  # kimlik sırası konuşma sırasıdır


def _kalem(teklif, not_):
    """Sipariş satırı. Tutar "adet x birim fiyat" ile tam çıkıyorsa öyle yazılır; temel
    ücret, asgari tutar ya da yuvarlama varsa toplam tek kalem olur."""
    kural, kurus = teklif.kural, teklif.hesap.kurus
    birim = kural.parameters[0]["coefficient_kurus"] if kural.rule_type == "per_unit" else 0
    ad, adet, fiyat = teklif.aciklama, 1, kurus
    if (birim and kurus % birim == 0 and not teklif.hesap.asgari_uygulandi
            and not teklif.hesap.yuvarlandi):
        adet, fiyat = kurus // birim, birim
        if not teklif.hesap.paket_notu:
            ad = kural.name
    kalem = {"quantity": adet, "unit_price_kurus": fiyat,
             "description": f"{ad} (not: {not_})" if not_ else ad}
    if getattr(kural, "product_id", None):
        kalem["product_id"] = kural.product_id
    return kalem


def _siparis_onayla(business_id, customer_id, taslak):
    sonuc, veri = taslak.tool_result, taslak.tool_result["data"]
    taslak_id, konusma_id = taslak.id, taslak.conversation_id
    try:
        teklif = estimate_price.quote(business_id=business_id, rule=veri["rule"],
                                      values=veri["values"])
    except (pricing.FiyatHatasi, pricing.KuralHatasi):
        teklif = None
    if teklif is None or teklif.hesap.kurus != veri["total_kurus"]:
        raise OnayHatasi(409, _FIYAT_DEGISTI)
    ozet = teklif.aciklama + (f" ({veri['note']})" if veri.get("note") else "")
    cevap = ""

    def ayni_islemde(siparis):
        nonlocal cevap
        if not _tuket(taslak_id, sonuc, siparis.reference_code):
            return False
        cevap = (f"Siparişiniz alındı. Sipariş kodunuz {siparis.reference_code}: {ozet}, "
                 f"toplam {tl(siparis.total_kurus)}. Ödeme alınmadı; ödeme ve teslimatı "
                 "işletmeyle görüşebilirsiniz. Siparişinizin durumunu buradan ya da Siparişlerim "
                 "sayfasından takip edebilirsiniz.")
        _tur_yaz(business_id, konusma_id, SIPARIS_ONAYI, f"Siparişi onaylıyorum: {ozet}",
                 siparis, cevap)
        return True

    siparis = orders.create_order(business_id=business_id, customer_id=customer_id,
                                  items=[_kalem(teklif, veri.get("note"))],
                                  before_commit=ayni_islemde)
    if siparis is None:
        raise OnayHatasi(409, _KULLANILDI)
    return cevap


def _iptal_onayla(business_id, customer_id, taslak):
    sonuc, kod = taslak.tool_result, taslak.tool_result["data"]["reference_code"]
    taslak_id, konusma_id = taslak.id, taslak.conversation_id
    cevap = f"{kod} kodlu siparişiniz iptal edildi."

    def ayni_islemde(siparis):
        if not _tuket(taslak_id, sonuc, kod):
            return False
        _tur_yaz(business_id, konusma_id, IPTAL_ONAYI, f"{kod} siparişimin iptalini onaylıyorum",
                 siparis, cevap)
        return True

    siparis = orders.cancel_customer_order(business_id=business_id, customer_id=customer_id,
                                           reference_code=kod, before_commit=ayni_islemde)
    if siparis is None:
        raise OnayHatasi(409, _IPTAL_EDILEMEZ)
    return cevap


def confirm(*, business_id, customer_id, draft_id):
    """Müşterinin onayladığı taslağı uygular; olmazsa OnayHatasi, hiçbir şey yazılmaz."""
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    taslak = _taslak(business_id, customer_id, require_id(draft_id, "draft_id"))
    veri = (taslak.tool_result or {}).get("data") if taslak is not None else None
    durum = (veri or {}).get("status")
    if durum == ONAYLANDI:
        raise OnayHatasi(409, _KULLANILDI)
    if durum != BEKLIYOR:
        raise OnayHatasi(404, _YOK)
    if taslak.tool_name not in (db.session.get(Business, business_id).enabled_tools or ()):
        raise OnayHatasi(409, _KAPALI)
    konusma_id, siparis_mi = taslak.conversation_id, taslak.tool_name == prepare_order.NAME
    uygula = _siparis_onayla if siparis_mi else _iptal_onayla
    cevap = uygula(business_id, customer_id, taslak)
    return Onay(db.session.get(Conversation, konusma_id), cevap,
                SIPARIS_ONAYI if siparis_mi else IPTAL_ONAYI)
