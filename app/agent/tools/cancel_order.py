"""Araç: cancel_order. İptal özeti hazırlar, siparişi iptal ETMEZ.

Yalnızca müşterinin bu işletmedeki "Hazırlanıyor" durumundaki siparişi iptal
edilebilir. İptal, müşteri düğmeye basınca olur (services/chat_orders.py).
"""
from ...models import ORDER_STATUSES
from ...money import tl
from ...services import orders
from ._result import error, ok

NAME = "cancel_order"
DESCRIPTION = ("Müşteri siparişini iptal etmek isteyince iptal özeti hazırlar; iptal etmez, müşteri "
               "düğmeyle onaylar. Kod söylenmediyse reference_code boş bırak, kod isteme.")
INPUT_SCHEMA = {
    "type": "object",
    "properties": {"reference_code": {"type": "string", "maxLength": 50}},
    "additionalProperties": False,
}
IPTAL_EDILEBILIR = "preparing"
_EN_COK = 10


def _kalemler(siparis):
    return [k.description if k.quantity == 1 else f"{k.quantity} x {k.description}"
            for k in siparis.items]


def run(args, *, business_id, customer_id, **_context):
    kod = (args.get("reference_code") or "").strip()
    if kod:
        siparis = orders.get_customer_order(business_id=business_id, customer_id=customer_id,
                                            reference_code=kod)
        if siparis is None:
            return error("Bu kodla size ait bir sipariş bulunamadı.")
    else:
        acik = [s for s in orders.list_customer_orders(business_id=business_id, customer_id=customer_id)
                if s.status == IPTAL_EDILEBILIR]
        if not acik:
            return ok({"status": "none_cancellable"},
                      "İptal edilebilecek siparişiniz yok; yalnızca hazırlanan siparişler iptal edilebilir.")
        if len(acik) > 1:
            return ok({"status": "choose_order",
                       "orders": [{"reference_code": s.reference_code, "total": tl(s.total_kurus),
                                   "items": _kalemler(s)} for s in acik[:_EN_COK]]},
                      "Birden fazla siparişiniz iptal edilebilir. Hangisini iptal etmek istersiniz?")
        siparis = acik[0]

    durum = ORDER_STATUSES[siparis.status]
    if siparis.status != IPTAL_EDILEBILIR:
        return ok({"status": "not_cancellable", "reference_code": siparis.reference_code,
                   "status_label": durum},
                  f"{siparis.reference_code} iptal edilemez, durumu: {durum}. "
                  "Yalnızca hazırlanan siparişler iptal edilebilir.")
    return ok({
        "status": "awaiting_confirmation",
        "reference_code": siparis.reference_code,
        "status_label": durum,
        "total": tl(siparis.total_kurus),
        "items": _kalemler(siparis),
        "tell_customer": "Sipariş henüz iptal edilmedi. Müşteriden aşağıdaki \"İptali onayla\" "
                         "düğmesine basmasını iste.",
    }, f"{siparis.reference_code} ({'; '.join(_kalemler(siparis))}) için iptal onayı bekleniyor.")
