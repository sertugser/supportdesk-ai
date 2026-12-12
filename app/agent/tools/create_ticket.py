"""Araç: create_ticket (SD-06/B), insana yönlendirme.

Ajanın çözemediği ya da yetkisi olmayan işleri işletme sahibine bırakır.
Modelden yalnızca konu ve özet alınır. İşletme, müşteri ve konuşma sunucudan
gelir; öncelik modelden değil basit bir kelime kuralından belirlenir.

Bir konuşmada en fazla bir kayıt olur: ikinci çağrı aynı kaydı günceller
(servis katmanı: tickets.open_or_update_ticket).
"""
from ...services import tickets
from ._result import error, ok

NAME = "create_ticket"
DESCRIPTION = (
    "Çözemediğin, yetkin olmayan ya da müşterinin bir insanla görüşmek istediği "
    "durumlarda işletme sahibi için destek kaydı açar. Aynı konuşmada tekrar "
    "çağrılırsa mevcut kayıt güncellenir. Müşteri bilgisi otomatik eklenir."
)
_KONU_UZUNLUK = 200
_OZET_UZUNLUK = 2000
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {
            "type": "string",
            "description": "Kaydın kısa konusu, ör. 'Hasarlı ürün iadesi'",
            "maxLength": _KONU_UZUNLUK,
        },
        "summary": {
            "type": "string",
            "description": "Müşterinin isteğinin ve konuşmanın kısa özeti",
            "maxLength": _OZET_UZUNLUK,
        },
    },
    "required": ["subject", "summary"],
    "additionalProperties": False,
}

# Basit öncelik kuralı: bu sözcüklerden biri konu ya da özette geçerse "high".
_YUKSEK_ONCELIK = (
    "acil", "şikayet", "şikâyet", "hasar", "kırık", "bozuk", "yanlış",
    "iade", "geri ödeme", "para iadesi", "dolandır", "avukat",
)

_KONU_YOK = "Kaydı açabilmem için sorunu kısaca anlatır mısınız?"
_ACILAMADI = "Şu an destek kaydı açamadım. Lütfen biraz sonra tekrar deneyin."


def _kucult(metin):
    """Türkçe büyük I/İ harflerini doğru küçültür."""
    return metin.replace("I", "ı").replace("İ", "i").lower()


def priority_for(subject, summary):
    """Konu ve özete göre 'high' ya da 'normal'."""
    metin = _kucult(f"{subject} {summary}")
    return "high" if any(sozcuk in metin for sozcuk in _YUKSEK_ONCELIK) else "normal"


def run(args, *, business_id, customer_id, conversation_id, **_context):
    """Aracı çalıştırır; sonuç _result biçimindedir.

    args modelden gelir; kimlikler yalnızca anahtar kelime argümanlarından alınır.
    """
    if not isinstance(args, dict):
        args = {}
    konu = args.get("subject")
    ozet = args.get("summary")
    if not isinstance(konu, str) or not konu.strip():
        return error(_KONU_YOK)
    if not isinstance(ozet, str):
        ozet = ""
    konu = konu.strip()[:_KONU_UZUNLUK]
    ozet = ozet.strip()[:_OZET_UZUNLUK]

    kayit, yeni = tickets.open_or_update_ticket(
        business_id=business_id,
        customer_id=customer_id,
        conversation_id=conversation_id,
        subject=konu,
        summary=ozet,
        priority=priority_for(konu, ozet),
    )
    if kayit is None:
        # Konuşma bu müşteri ve işletmeyle eşleşmiyor: sunucu tarafında hata.
        return error(_ACILAMADI)

    veri = {
        "reference_code": kayit.reference_code,
        "created": yeni,
        "status": kayit.status,
        "priority": kayit.priority,
    }
    if yeni:
        mesaj = (f"Destek kaydınız açıldı, referans no: {kayit.reference_code}. "
                 "İşletme en kısa sürede size dönüş yapacak.")
    else:
        mesaj = (f"Bu konuşma için açılmış {kayit.reference_code} numaralı kaydınız "
                 "güncellendi. İşletme en kısa sürede size dönüş yapacak.")
    return ok(veri, mesaj)
