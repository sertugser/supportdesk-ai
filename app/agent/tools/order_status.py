"""Araç: get_order_status (SD-06/A).

Müşteri "siparişim nerede?" dediğinde siparişin gerçek durumunu veritabanından
getirir. Modelden yalnızca sipariş kodu alınır; business_id ve customer_id
sunucu tarafından (oturumdan) verilir, model bunları belirtse bile kullanılmaz.

Başkasının ya da başka işletmenin siparişi için "bulunamadı" ile aynı cevap
döner: kodun var olup olmadığı bilgisi sızmaz.
"""
from ...services import orders
from ._result import error, ok

NAME = "get_order_status"
DESCRIPTION = (
    "Müşterinin bu işletmedeki bir siparişinin durumunu, son güncelleme zamanını, "
    "kalemlerini ve tahmini teslim tarihini getirir. Sipariş kodu gerekir "
    "(ör. PL-2412-0007). Müşteri kodu vermediyse bu aracı çağırmadan önce kodu sor."
)
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "reference_code": {
            "type": "string",
            "description": "Müşterinin verdiği sipariş kodu, ör. PL-2412-0007",
            "maxLength": 50,
        },
    },
    "required": ["reference_code"],
    "additionalProperties": False,
}

_KOD_YOK = "Siparişinize bakabilmem için sipariş kodunu yazar mısınız? (ör. PL-2412-0007)"
_BULUNAMADI = (
    "Bu kodla size ait bir sipariş bulamadım. Kodu kontrol edip tekrar yazar mısınız?"
)
_EN_UZUN_KOD = 50


def _tl(kurus):
    """1234567 -> '12.345,67 TL'"""
    lira, kurus = divmod(kurus, 100)
    return f"{lira:,}".replace(",", ".") + f",{kurus:02d} TL"


def run(args, *, business_id, customer_id, **_context):
    """Aracı çalıştırır; sonuç _result biçimindedir.

    args modelden gelir; kimlikler yalnızca anahtar kelime argümanlarından alınır.
    """
    kod = args.get("reference_code") if isinstance(args, dict) else None
    if not isinstance(kod, str) or not kod.strip():
        return error(_KOD_YOK)
    if len(kod) > _EN_UZUN_KOD:
        return error(_BULUNAMADI)

    siparis = orders.get_customer_order(
        business_id=business_id, customer_id=customer_id, reference_code=kod
    )
    if siparis is None:
        return error(_BULUNAMADI)

    tahmini = siparis.estimated_delivery
    veri = {
        "reference_code": siparis.reference_code,
        "status": siparis.status,
        "status_label": siparis.status_label,
        "last_updated": siparis.updated_at.isoformat(timespec="minutes"),
        "estimated_delivery": tahmini.isoformat() if tahmini else None,
        "total": _tl(siparis.total_kurus),
        "items": [
            {
                "description": kalem.description,
                "quantity": kalem.quantity,
                "line_total": _tl(kalem.line_total_kurus),
            }
            for kalem in siparis.items
        ],
    }
    mesaj = f"{siparis.reference_code} kodlu siparişinizin durumu: {siparis.status_label}."
    if tahmini:
        mesaj += f" Tahmini teslim: {tahmini.strftime('%d.%m.%Y')}."
    return ok(veri, mesaj)
