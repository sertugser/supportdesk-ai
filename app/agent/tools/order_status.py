"""Araç: get_order_status (SD-06/A).

Müşteri "siparişim nerede?" dediğinde siparişin gerçek durumunu veritabanından
getirir. Modelden yalnızca sipariş kodu alınır; business_id ve customer_id
sunucu tarafından (oturumdan) verilir, model bunları belirtse bile kullanılmaz.

Kod isteğe bağlıdır: müşteri kodunu bilmiyorsa araç kodsuz çağrılır ve oturumdaki
müşterinin bu işletmedeki son siparişleri döner. Tek siparişi varsa ayrıntısı gelir.

Başkasının ya da başka işletmenin siparişi için "bulunamadı" ile aynı cevap
döner: kodun var olup olmadığı bilgisi sızmaz.
"""
from ...money import tl
from ...services import orders
from ._result import error, ok

NAME = "get_order_status"
# Açıklama her istekte modele gider: kısa tutulur.
DESCRIPTION = ("Sipariş durumu ve teslim tarihi. Kod verilmezse müşterinin kendi "
               "siparişlerini listeler.")
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "reference_code": {"type": "string", "maxLength": 50},
    },
    "additionalProperties": False,
}

_SIPARIS_YOK = (
    "Bu işletmede hesabınıza kayıtlı bir sipariş yok. "
    "Siparişiniz olduğunu düşünüyorsanız destek kaydı açabilirim."
)
_BULUNAMADI = (
    "Bu kodla size ait bir sipariş bulamadım. Kodu kontrol edip tekrar yazar mısınız?"
)
_EN_UZUN_KOD = 50
EN_COK_SIPARIS = 5


def _liste(siparisler):
    """Kodsuz çağrının sonucu: en yeni siparişler kısa hâlleriyle."""
    satirlar = [{
        "reference_code": s.reference_code,
        "status": s.status,
        "status_label": s.status_label,
        "estimated_delivery": s.estimated_delivery.isoformat() if s.estimated_delivery else None,
        "total": tl(s.total_kurus),
        "items": [kalem.description for kalem in s.items],
    } for s in siparisler[:EN_COK_SIPARIS]]
    veri = {"orders": satirlar, "total_count": len(siparisler)}
    if not siparisler:
        return ok(veri, _SIPARIS_YOK)
    kodlar = ", ".join(f"{s['reference_code']} ({s['status_label']})" for s in satirlar)
    return ok(veri, f"Siparişleriniz: {kodlar}.")


def run(args, *, business_id, customer_id, **_context):
    """Aracı çalıştırır; sonuç _result biçimindedir.

    args modelden gelir; kimlikler yalnızca anahtar kelime argümanlarından alınır.
    """
    args = {} if args is None else args
    kod = (args.get("reference_code") or "") if isinstance(args, dict) else None
    if not isinstance(kod, str) or len(kod) > _EN_UZUN_KOD:
        return error(_BULUNAMADI)
    if not kod.strip():
        siparisler = orders.list_customer_orders(business_id=business_id, customer_id=customer_id)
        return _ayrinti(siparisler[0]) if len(siparisler) == 1 else _liste(siparisler)

    siparis = orders.get_customer_order(
        business_id=business_id, customer_id=customer_id, reference_code=kod
    )
    return _ayrinti(siparis) if siparis else error(_BULUNAMADI)


def _ayrinti(siparis):
    tahmini = siparis.estimated_delivery
    veri = {
        "reference_code": siparis.reference_code,
        "status": siparis.status,
        "status_label": siparis.status_label,
        "last_updated": siparis.updated_at.isoformat(timespec="minutes"),
        "estimated_delivery": tahmini.isoformat() if tahmini else None,
        "total": tl(siparis.total_kurus),
        "items": [
            {
                "description": kalem.description,
                "quantity": kalem.quantity,
                "line_total": tl(kalem.line_total_kurus),
            }
            for kalem in siparis.items
        ],
    }
    mesaj = f"{siparis.reference_code} kodlu siparişinizin durumu: {siparis.status_label}."
    if tahmini:
        mesaj += f" Tahmini teslim: {tahmini.strftime('%d.%m.%Y')}."
    return ok(veri, mesaj)
