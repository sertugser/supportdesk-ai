"""Sohbet açılınca gösterilen öneri düğmeleri: "PL-2612-0001 kodlu siparişim ne durumda?" gibi.

Öneriler işletmenin ve müşterinin gerçek verisinden kurulur; her biri açık bir
aracı çalıştıracak bir sorudur. Müşteri ne yazacağını düşünmeden asistanın neler
yapabildiğini görür. Kapalı araç için öneri çıkmaz.
"""
from . import knowledge, orders, pricing
from ._scope import require_id

EN_COK_ONERI = 4
YETKILI = "Bir yetkiliyle görüşmek istiyorum."

# Parametre adı ya da birimi -> örnek değer. Bilinmeyen parametrede soru genel kalır.
_ORNEK_DEGER = {"gram": 200, "g": 200, "saat": 3, "adet": 100, "sayfa": 50, "yaprak": 50,
                "kg": 2, "m2": 2, "metre": 2, "m": 2, "cm": 20, "dakika": 30}


def _siparis_sorusu(business_id, customer_id):
    for siparis in orders.list_customer_orders(business_id=business_id, customer_id=customer_id):
        if siparis.status != "cancelled":
            return f"{siparis.reference_code} kodlu siparişim ne durumda?"
    return None


def _kural_sorusu(kural):
    try:
        params = pricing.rule_parameters(kural)
    except pricing.KuralHatasi:
        return None
    if not params:
        return f"{kural.name} kaç para?"
    parcalar = []
    for p in params:
        ad, birim = pricing.normalize(p["name"]), pricing.normalize(p["unit"])
        if ad in _ORNEK_DEGER:
            parcalar.append(f"{_ORNEK_DEGER[ad]} {p['name']}")
        elif birim in _ORNEK_DEGER:
            parcalar.append(f"{_ORNEK_DEGER[birim]} {p['unit']}")
        else:
            return f"{kural.name} için fiyat alabilir miyim?"
    return f"{kural.name} için {', '.join(parcalar)} fiyatı ne olur?"


def _urun_sorusu(urun):
    birim = urun.parameters[0]["unit"] or "adet"
    miktar = urun.paket * 2 if urun.paket > 1 else 10
    return f"{miktar} {birim} {urun.name} kaç para?"


def _fiyat_sorusu(business_id):
    for kural in pricing.list_active_rules(business_id=business_id):
        soru = _kural_sorusu(kural)
        if soru:
            return soru
    urunler = pricing.list_product_rules(business_id=business_id)
    return _urun_sorusu(urunler[0]) if urunler else None


def _bilgi_sorusu(business_id):
    kayitlar = knowledge.list_entries(business_id=business_id)
    return f"{kayitlar[0].title} hakkında bilgi verir misiniz?" if kayitlar else None


def suggestions(*, business_id, customer_id, tools):
    """Bu müşteriye bu işletmede gösterilecek öneri soruları (en fazla EN_COK_ONERI).

    tools: işletmenin açık araç adları (registry.enabled_tools). Veri yoksa o
    araç için öneri çıkmaz; destek kaydı önerisi veri gerektirmez.
    """
    business_id = require_id(business_id, "business_id")
    customer_id = require_id(customer_id, "customer_id")
    acik = set(tools or ())
    oneriler = []
    if "get_order_status" in acik:
        oneriler.append(_siparis_sorusu(business_id, customer_id))
    if "estimate_price" in acik:
        oneriler.append(_fiyat_sorusu(business_id))
    if "search_knowledge" in acik:
        oneriler.append(_bilgi_sorusu(business_id))
    if "create_ticket" in acik:
        oneriler.append(YETKILI)
    return [o for o in oneriler if o][:EN_COK_ONERI]

