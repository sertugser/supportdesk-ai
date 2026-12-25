"""Araç: prepare_order. Sipariş özeti hazırlar, sipariş AÇMAZ.

Tutar estimate_price ile aynı koddan gelir. Sonuç müşteriye onay düğmeli kart olarak
gösterilir; sipariş ancak müşteri düğmeye basınca açılır (services/chat_orders.py).
"""
from ...money import tl
from ...services import pricing
from . import estimate_price
from ._result import error, ok

NAME = "prepare_order"
DESCRIPTION = ("Müşteri sipariş vermek isteyince sipariş özeti hazırlar; sipariş açmaz, müşteri "
               "düğmeyle onaylar. rule ve values fiyat aracındakiyle aynıdır, ör. {\"adet\": 3}. "
               "note: müşterinin söylediği beden, renk, yazı gibi ayrıntı. Miktar belli değilse sor. "
               "Her ürün için ayrı çağır.")
_NOT_UZUNLUK = 120
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "rule": {"type": "string", "maxLength": 120},
        "values": {"type": "object"},
        "note": {"type": "string"},
    },
    "additionalProperties": False,
}


def run(args, *, business_id, **_context):
    fiyat = estimate_price.run(args, business_id=business_id)
    if not fiyat["ok"] or fiyat["data"]["status"] != "estimated":
        return fiyat  # ürün belirsiz, miktar eksik ya da geçersiz: model müşteriye sorar
    kural, degerler = fiyat["data"]["rule"], args.get("values") or {}
    try:
        teklif = estimate_price.quote(business_id=business_id, rule=kural, values=degerler)
    except pricing.FiyatHatasi as hata:
        return error(str(hata))
    toplam = tl(teklif.hesap.kurus)
    not_ = " ".join((args.get("note") or "").split())[:_NOT_UZUNLUK]
    return ok({
        "status": "awaiting_confirmation",
        "rule": kural,
        "values": degerler,
        "summary": teklif.aciklama,
        "note": not_,
        "total": toplam,
        "total_kurus": teklif.hesap.kurus,
        "steps": teklif.hesap.adimlar,
        "tell_customer": "Sipariş henüz açılmadı. Müşteriye özeti söyle ve aşağıdaki "
                         "\"Siparişi onayla\" düğmesine basmasını iste.",
    }, f"Sipariş özeti: {teklif.aciklama}{f' ({not_})' if not_ else ''}, toplam {toplam}. Onay bekliyor.")
