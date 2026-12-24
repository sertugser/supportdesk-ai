"""Araç: suggest_products. Bütçeye ve miktara uyan ürünler; fiyatlar koddan gelir.

Hangisinin müşteriye uygun olduğunu (hediye, ofis...) model seçer; aday listesi ve
fiyatlar yalnızca işletmenin satıştaki ürünleri ve fiyat kurallarıdır.
"""
from ...money import tl
from ...services import pricing, products
from . import estimate_price
from ._result import error, ok

NAME = "suggest_products"
DESCRIPTION = ("Müşteri öneri isteyince (\"anneme ne alabilirim?\", \"500 liraya ne var?\") ya da ne "
               "sattığınızı sorunca ürünleri fiyatlarıyla listeler. max_total_tl: toplam bütçe, "
               "yoksa boş bırak. quantity: kaç birim, varsayılan 1. Dönenlerden en uygun 2-3 ürünü "
               "kısa nedeniyle öner; listede olmayan ürün önerme.")
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "max_total_tl": {"type": "number", "minimum": 1, "maximum": 10_000_000},
        "quantity": {"type": "integer", "minimum": 1, "maximum": 100_000},
    },
    "additionalProperties": False,
}
_EN_COK = 20
_EN_UCUZ = 3  # bütçeye uyan yoksa gösterilecek en ucuz ürün sayısı
_ACIKLAMA_UZUNLUK = 120


def _adaylar(business_id, adet):
    """[(kurus, ürün bilgisi)]: paneldeki ürünler ve yalnızca adet isteyen kurallar.

    Gram, saat gibi işe özel değer isteyen kural önerilmez: fiyatı bilinmeden söylenemez."""
    aciklamalar = {pricing.normalize(u.name): u.description or ""
                   for u in products.list_products(business_id=business_id)}
    kurallar, urunler = estimate_price.sources(business_id)
    sonuc = []
    for kural in kurallar + urunler:
        try:
            params = pricing.rule_parameters(kural)
            urun_mu = isinstance(kural, pricing.UrunKurali)
            if not urun_mu and any(pricing.normalize(p["name"]) != "adet" for p in params):
                continue
            hesap = pricing.calculate(kural, {p["name"]: adet for p in params})
        except (pricing.KuralHatasi, pricing.FiyatHatasi):
            continue
        sonuc.append((hesap.kurus, {
            "name": kural.name,
            "description": aciklamalar.get(pricing.normalize(kural.name), "")[:_ACIKLAMA_UZUNLUK],
            "unit": params[0]["unit"] if params else "",
            "total": tl(hesap.kurus),
            **({"pack": hesap.paket_notu} if hesap.paket_notu else {})}))
    return sorted(sonuc, key=lambda a: (-a[0], a[1]["name"]))


def run(args, *, business_id, **_context):
    adet, butce = args.get("quantity") or 1, args.get("max_total_tl")
    adaylar = _adaylar(business_id, adet)
    if not adaylar:
        return error("Listelenecek fiyatlı ürün yok; ürünler için işletmeye danışın.")
    uyan = adaylar if butce is None else [a for a in adaylar if a[0] <= round(butce * 100)]
    veri = {"quantity": adet, "within_budget": bool(uyan), "total_count": len(uyan),
            "products": [bilgi for _, bilgi in (uyan[:_EN_COK] or adaylar[::-1][:_EN_UCUZ])]}
    if butce is not None:
        veri["budget"] = tl(round(butce * 100))
    if not uyan:
        return ok(veri, f"{veri['budget']} bütçeye uyan ürün yok; en uygun fiyatlılar listelendi.")
    return ok(veri, f"{len(uyan)} ürün bulundu.")
