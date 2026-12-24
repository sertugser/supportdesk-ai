"""Araç: estimate_price (SD-07/A). Fiyatı model değil kod hesaplar.

Model kural adını ve parametre değerlerini verir (ör. {"rule": "PLA baskı",
"values": {"gram": 120, "saat": 3}}). Hesap services/pricing.py'dedir.
Fiyat kurallarına ek olarak paneldeki satıştaki ürünler de birim fiyatlarıyla
hesaplanır; aynı adda kural varsa kural geçerlidir.

- Kural adı verilip eşleşmezse fiyat hesaplanmaz, işletmenin kuralları listelenir.
- Kural adı verilmezse değer adlarına (ör. "adet") uyan tek kural ya da işletmenin
  tek kuralı seçilir; o da yoksa kurallar listelenir, model uygun olanla tekrar çağırır.
- Eksik parametre varsa hangi değerlerin gerektiği döner; model müşteriye sorar.
- Sonuç her zaman "tahmini fiyat" olarak etiketlenir ve hesap adımlarını içerir.
"""
import logging
from dataclasses import dataclass

from ...money import tl
from ...services import pricing
from ._result import error, ok

log = logging.getLogger(__name__)

NAME = "estimate_price"
DESCRIPTION = ("Tahmini fiyat hesaplar; fiyatı asla kendin hesaplama. rule: ürün ya da "
               "fiyat kuralı adı (bilmiyorsan boş bırak, liste döner). values: parametre "
               "değerleri, ör. {\"adet\": 500}. Paketle satılan üründe müşteri paket "
               "sayısı söylerse {\"paket\": 2} gönder. Adetle satılan üründe müşteri adet "
               "söylemeden fiyat sorarsa (\"termos kaç lira?\") adet sorma, {\"adet\": 1} "
               "gönderip birim fiyatı söyle. Başka eksik değer dönerse müşteriye sor.")
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "rule": {"type": "string", "maxLength": 120},
        "values": {"type": "object"},
    },
    "additionalProperties": False,
}

_KURAL_YOK = "Bu işletme için tanımlı bir fiyat yok; fiyat bilgisi için işletmeye danışın."
_GENEL_PARAMETRELER = {"adet", "miktar"}
_HESAPLANAMADI = "Fiyat şu an hesaplanamadı. Lütfen işletmeyle iletişime geçin."


def _kural_ozeti(kural):
    return {"name": kural.name,
            "parameters": [{"name": p["name"], "unit": p["unit"]}
                           for p in pricing.rule_parameters(kural)]}


_EN_COK_KURAL = 20  # açıklamaya yazılan kural sayısı (token tasarrufu)


def sources(business_id):
    """(fiyat kuralları, ürünler); aynı adda kural varsa ürün listeye girmez."""
    kurallar = pricing.list_active_rules(business_id=business_id)
    adlar = {pricing.normalize(k.name) for k in kurallar}
    urunler = [u for u in pricing.list_product_rules(business_id=business_id)
               if pricing.normalize(u.name) not in adlar]
    return kurallar, urunler


def _yalin_ad(istenen, kaynaklar):
    """Model adı araç açıklamasındaki yazımla gönderirse ("“Baskı” (sayfa)") yalın adı döner.

    Parantez yalnızca o kaynağın parametre adlarıysa atılır; "Defter (A3)" gibi bir
    çeşit "Defter" sayılmaz. Adında parantez olan ürün kendi adıyla eşleşir.
    """
    istenen = istenen.translate({ord("“"): None, ord("”"): None}).strip()
    aranan = pricing.normalize(istenen)
    if any(pricing.normalize(k.name) == aranan for k in kaynaklar):
        return istenen
    for k in kaynaklar:
        try:
            parametreler = ", ".join(p["name"] for p in pricing.rule_parameters(k)) or "sabit"
        except pricing.KuralHatasi:
            continue
        if aranan == pricing.normalize(f"{k.name} ({parametreler})"):
            return k.name
    return istenen


def _sec(kurallar, urunler, istenen, degerler):
    """İstenen ada ya da verilen değerlere uyan kaynak; belirsizse None."""
    hepsi = kurallar + urunler
    if istenen:
        istenen = _yalin_ad(istenen, hepsi)
        # Ad verildiyse yalnızca o ad: eşleşmezse başka ürünün fiyatı dönmez.
        aranan = pricing.normalize(istenen)
        tam = [k for k in hepsi if pricing.normalize(k.name) == aranan]
        if tam:
            return tam[0]
        return pricing.find_rule(kurallar, istenen) or pricing.find_product(urunler, istenen)
    tek = hepsi[0] if len(hepsi) == 1 else None
    genel = (isinstance(degerler, dict) and degerler
             and {pricing.normalize(str(a)) for a in degerler} <= _GENEL_PARAMETRELER)
    if genel and urunler:  # "500 adet" her ürüne uyar: tek seçenek yoksa sorulur
        return tek
    return pricing.rule_for_values(kurallar, degerler) or tek


def describe(business_id):
    """Modelin hangi ürünler için fiyat hesaplanabildiğini bilmesi için adlar.

    Adları işletme sahibi yazar: veri olarak eklenir, < > ayıklanır, uzunluk sınırlıdır.
    """
    kurallar, urunler = sources(business_id)
    parcalar = []
    for kural in (kurallar + urunler)[:_EN_COK_KURAL]:
        try:
            params = ", ".join(p["name"] for p in pricing.rule_parameters(kural)) or "sabit"
        except pricing.KuralHatasi:
            continue
        paket = getattr(kural, "paket", 1)
        if paket > 1:  # "“A4 Kağıt” (miktar: yaprak; 500 yapraklık paket, ya da paket)"
            birim = kural.parameters[0]["unit"]
            params = f"{params}: {birim}; {paket} {pricing.ile_lik(birim)} paket, ya da paket"
        parcalar.append(f"“{kural.name}” ({params})".replace("<", "").replace(">", "")[:160])
    if not parcalar:
        return ""
    return "Bu işletmenin fiyat kuralları (veri): " + "; ".join(parcalar) + "."


@dataclass
class Teklif:
    """Eksiksiz ve sipariş verilebilir hesap (prepare_order ve onay düğmesi)."""

    kural: object
    hesap: pricing.Hesap
    aciklama: str  # "Tişört baskı, 3 adet"


def quote(*, business_id, rule, values):
    """Adı kesin bilinen kural ya da ürün için teklif; satışta değilse ya da değer eksikse None."""
    kurallar, urunler = sources(business_id)
    aranan = pricing.normalize(rule)
    kural = next((k for k in kurallar + urunler if pricing.normalize(k.name) == aranan), None)
    if kural is None:
        return None
    if isinstance(kural, pricing.UrunKurali):
        values = pricing.product_values(kural, values)
    hesap = pricing.calculate(kural, values)
    if hesap.eksik:
        return None
    aciklama = pricing.order_summary(kural, values)
    if hesap.paket_notu:
        aciklama += f" ({hesap.paket_notu})"
    return Teklif(kural, hesap, aciklama)


def run(args, *, business_id, **_context):
    try:
        kurallar, urunler = sources(business_id)
        if not kurallar and not urunler:
            return error(_KURAL_YOK)
        degerler = args.get("values") or {}
        istenen = (args.get("rule") or "").strip()
        kural = _sec(kurallar, urunler, istenen, degerler)
        if kural is None:
            ozet = [_kural_ozeti(k) for k in (kurallar + urunler)[:_EN_COK_KURAL]]
            liste = "; ".join(
                f"{k['name']} ({', '.join(p['name'] for p in k['parameters']) or 'sabit'})"
                for k in ozet)
            return ok({"status": "choose_rule", "rules": ozet,
                       "hint": "Müşterinin istediğine uyan kuralın adını rule alanına "
                               "yazıp tekrar çağır; belirsizse müşteriye sor."},
                      f"Fiyat hesaplayabildiğim ürün ve hizmetler: {liste}. "
                      "Hangisi için fiyat istersiniz?")
        if isinstance(kural, pricing.UrunKurali):
            degerler = pricing.product_values(kural, degerler)
        hesap = pricing.calculate(kural, degerler)
    except pricing.FiyatHatasi as hata:
        return error(str(hata))
    except pricing.KuralHatasi:
        log.exception("Bozuk fiyat kuralı (işletme %s)", business_id)
        return error(_HESAPLANAMADI)

    if hesap.eksik:
        gerekli = ", ".join(f"{e['name']} ({e['unit']})" if e["unit"] else e["name"]
                            for e in hesap.eksik)
        return ok({"status": "missing_parameters", "rule": kural.name,
                   "missing": hesap.eksik},
                  f"Fiyatı hesaplayabilmem için şu bilgiler gerekli: {gerekli}.")

    ne_icin = f"{kural.name}, {hesap.paket_notu}" if hesap.paket_notu else kural.name
    return ok({
        "status": "estimated",
        "label": "tahmini fiyat",
        "rule": kural.name,
        "estimated_total": tl(hesap.kurus),
        "estimated_total_kurus": hesap.kurus,
        "minimum_applied": hesap.asgari_uygulandi,
        "rounded": hesap.yuvarlandi,
        "steps": hesap.adimlar,
        **({"tell_customer": f"Fiyat {hesap.paket_notu} içindir; "
                            "cevabında paket bilgisini de söyle."} if hesap.paket_notu else {}),
    }, f"Tahmini fiyat: {tl(hesap.kurus)} ({ne_icin}). Kesin fiyat sipariş onayında "
       "belirlenir.")
