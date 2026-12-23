"""Demo verisi: python scripts/seed.py --reset

Üç örnek işletme (PrintLab 3D, Kağıt Köşesi, Renk Atölyesi), sahipleri, müşteriler, ürünler,
fiyat kuralları, SSS kayıtları ve farklı durumlarda siparişler kurar. Her şey
uydurmadır; gerçek kişi verisi yoktur. Hesaplar: docs/demo-accounts.md
README'nin kaynak gösterdiği değerlendirme sonucu (OLCUM_DOSYASI) da eval_runs'a
eklenir; ana sayfadaki ölçüm satırı ve /owner/eval bunu gösterir.

--reset tüm tabloları silip baştan kurar; böylece her prova ve değerlendirme
aynı noktadan başlar. --reset olmadan, veritabanında kullanıcı varsa hiçbir
şey yapmaz (yanlışlıkla veri silinmesin). --ekle hiçbir şey silmeden yalnızca
eksik örnek işletmeleri ve hesaplarını ekler.

Veri, uygulamanın kendi servisleriyle yazılır (kullanıcı, işletme, ürün,
sipariş); böylece panelden girilen veriyle aynı kurallardan geçer.
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Business, EvalRun, KnowledgeEntry, PricingRule, User  # noqa: E402
from app.services import orders, products, tenants  # noqa: E402
from app.services.accounts import create_user  # noqa: E402
from scripts.demo_renk_atolyesi import RENK_ATOLYESI  # noqa: E402

DEMO_SIFRE = "demo12345"
MUSTERILER = ("ayse", "mehmet", "zeynep", "elif", "can", "deniz", "burak", "selin")
# README'nin kaynak gösterdiği değerlendirme; dosya yoksa ölçüm kaydı atlanır.
OLCUM_DOSYASI = KOK / "eval/results/20261216-141654.json"

# Sipariş durumları sırayla ilerler; geçmiş tablosu da bu sırayla dolar.
_AKIS = ("preparing", "printing", "shipped", "delivered")

PRINTLAB = {
    "owner": "printlab",
    "name": "PrintLab 3D",
    "slug": "printlab-3d",
    "description": "PLA, PETG ve ABS ile 3D baskı atölyesi: prototip, yedek parça, maket.",
    "tone": "friendly",
    "working_hours": "Hafta içi 09:00-18:00, Cumartesi 10:00-14:00",
    "never_rules": "İndirim sözü verme. Kesin teslim tarihi verme, tahmini tarihi söyle.",
    "routing_rules": "Hasarlı ürün, iade ve fatura sorunlarında destek kaydı aç.",
    "products": [
        ("PLA Filament", "1 kg makara, 1.75 mm, 10 renk", 65000, "makara"),
        ("PETG Filament", "1 kg makara, 1.75 mm, şeffaf ve siyah", 80000, "makara"),
        ("3D Model Tasarım", "Ölçüden ya da çizimden baskıya hazır model", 40000, "saat"),
    ],
    "rules": [
        # (ad, temel, gram katsayısı, saat katsayısı, asgari) kuruş
        ("PLA baskı", 5000, 150, 2500, 10000),
        ("PETG baskı", 5000, 200, 3000, 12000),
        ("ABS baskı", 5000, 220, 3500, 12000),
    ],
    "knowledge": [
        ("Teslim süresi",
         "Standart baskılar sipariş onayından sonra 3-5 iş günü içinde hazırlanır. "
         "Büyük ya da çok parçalı işlerde süre 7-10 iş günüdür. Kargo süresi buna dahil "
         "değildir, kargo 1-3 iş günü sürer."),
        ("PLA, PETG ve ABS farkı",
         "PLA kolay basılır, maket ve dekoratif parçalar için uygundur ama 55 derecenin "
         "üstünde yumuşar. PETG darbeye ve neme dayanıklıdır, dış mekân ve mekanik "
         "parçalar için önerilir. ABS ısıya en dayanıklı olanıdır (yaklaşık 95 derece), "
         "araç içi parçalar için uygundur ama kokulu basılır."),
        ("İade ve değişim",
         "Kişiye özel üretilen baskılarda cayma hakkı yoktur. Baskı hatası ya da kargoda "
         "hasar varsa teslimden sonra 14 gün içinde fotoğrafla bildirin; ücretsiz yeniden "
         "baskı ya da iade yapılır."),
        ("Dosya formatları",
         "STL, OBJ ve 3MF dosyaları kabul edilir. Dosyanız yoksa 3D Model Tasarım "
         "hizmetiyle ölçü ya da çizimden model hazırlanır."),
        ("Fiyatlandırma",
         "Baskı fiyatı malzemeye göre temel ücret, parça ağırlığı (gram) ve baskı süresi "
         "(saat) ile hesaplanır. Kesin fiyat dosya incelendikten sonra verilir."),
        ("Kargo ve teslimat",
         "Türkiye'nin her yerine anlaşmalı kargo ile gönderim yapılır. 750 TL üzeri "
         "siparişlerde kargo ücretsizdir. Atölyeden elden teslim de mümkündür."),
    ],
    # (müşteri, kalemler, son durum, tahmini teslim günü farkı)
    "orders": [
        ("ayse", [("PLA baskı: telefon standı", 1, 18000)], "printing", 3),
        ("mehmet", [("PETG baskı: drone kol parçası", 2, 22500)], "shipped", 1),
        ("ayse", [("ABS baskı: araç içi klips", 4, 6000)], "delivered", -5),
        ("zeynep", [("PLA Filament", 1, None)], "preparing", 5),
        ("mehmet", [("PLA baskı: masa düzenleyici", 1, 24500)], "cancelled", None),
    ],
}

KAGIT_KOSESI = {
    "owner": "kagitkosesi",
    "name": "Kağıt Köşesi",
    "slug": "kagit-kosesi",
    "description": "Kırtasiye ve baskı merkezi: defter, kalem, fotokopi, toplu baskı.",
    "tone": "formal",
    "working_hours": "Her gün 08:30-20:00",
    "never_rules": "Stokta olmayan ürün için tarih sözü verme.",
    "routing_rules": "Kurumsal toplu siparişlerde destek kaydı aç.",
    "products": [
        ("Kurşun Kalem", "HB, silgili", 1250, "adet"),
        ("A4 Defter", "80 yaprak, kareli", 4500, "adet"),
        ("Fosforlu Kalem Seti", "6 renk", 8900, "set"),
        ("A4 Fotokopi Kağıdı", "80 g, 500 yaprak", 18500, "500 yaprak"),
        ("Kartvizit", "350 g mat kuşe, çift yüz", 25000, "100 adet"),
    ],
    "rules": [
        # (ad, sayfa katsayısı, asgari) kuruş: birim fiyat x sayfa
        ("Siyah beyaz baskı", 100, 500),
        ("Renkli baskı", 400, 1000),
    ],
    "knowledge": [
        ("Toplu baskı teslim süresi",
         "500 sayfaya kadar baskılar aynı gün, daha büyük işler 1-2 iş günü içinde "
         "hazırlanır. Dosyayı PDF olarak göndermeniz yeterlidir."),
        ("Spiral cilt ve ciltleme",
         "Baskı yaptırdığınız dosyalar için spiral cilt yapılır. 100 sayfaya kadar spiral "
         "cilt 35 TL'dir, şeffaf kapak dahildir."),
        ("İade koşulları",
         "Açılmamış ve kullanılmamış kırtasiye ürünleri 14 gün içinde fişle iade edilebilir. "
         "Kişiye özel baskı işleri iade edilmez; baskı hatası varsa yeniden basılır."),
        ("Mağaza ve çalışma saatleri",
         "Mağazamız her gün 08:30-20:00 arasında açıktır. Siparişlerinizi mağazadan teslim "
         "alabilir ya da kargo ile isteyebilirsiniz."),
        ("Kargo",
         "Siparişler 1-2 iş gününde kargoya verilir. 500 TL üzeri siparişlerde kargo "
         "ücretsizdir."),
    ],
    "orders": [
        ("zeynep", [("A4 Defter", 3, None), ("Kurşun Kalem", 10, None)], "preparing", 2),
        ("ayse", [("Renkli baskı: 200 sayfa", 200, 400)], "printing", 1),
        ("mehmet", [("Fosforlu Kalem Seti", 2, None)], "delivered", -3),
        ("ayse", [("Siyah beyaz baskı: 500 sayfa", 500, 100)], "shipped", 1),
    ],
}

ISLETMELER = (PRINTLAB, KAGIT_KOSESI, RENK_ATOLYESI)


class SeedHatasi(RuntimeError):
    pass


def _kurallar(isletme_id, veri):
    for kural in veri["rules"]:
        if isinstance(kural, dict):  # adet başı, istenirse temel ücretle
            ad, tip = kural["name"], kural["rule_type"]
            temel, asgari = kural.get("temel", 0), kural.get("asgari", 0)
            parametreler = [{"name": "adet", "unit": "adet", "coefficient_kurus": kural["adet"]}]
        elif len(kural) == 5:  # 3D baskı: temel + gram + saat
            ad, temel, gram, saat, asgari = kural
            parametreler = [
                {"name": "gram", "unit": "g", "coefficient_kurus": gram},
                {"name": "saat", "unit": "saat", "coefficient_kurus": saat},
            ]
            tip = "linear"
        else:  # baskı: sayfa başı
            ad, sayfa, asgari = kural
            temel, tip = 0, "per_unit"
            parametreler = [{"name": "sayfa", "unit": "sayfa", "coefficient_kurus": sayfa}]
        db.session.add(PricingRule(
            business_id=isletme_id, name=ad, rule_type=tip, base_kurus=temel,
            parameters=parametreler, unit_label="", min_kurus=asgari, rounding_kurus=100))


def _siparisler(isletme_id, veri, kullanicilar, urunler, bugun, simdi):
    for musteri, kalemler, son_durum, gun in veri["orders"]:
        girdiler = []
        for ad, adet, fiyat in kalemler:
            if fiyat is None:  # katalog ürünü: fiyat üründen gelir
                girdiler.append({"product_id": urunler[ad], "quantity": adet})
            else:
                girdiler.append({"description": ad, "quantity": adet, "unit_price_kurus": fiyat})
        teslim = bugun + timedelta(days=gun) if gun is not None else None
        siparis = orders.create_order(
            business_id=isletme_id, customer_id=kullanicilar[musteri], items=girdiler,
            estimated_delivery=teslim, now=simdi)
        if siparis is None:
            raise SeedHatasi(f"Sipariş oluşturulamadı: {veri['name']} / {musteri}")
        if son_durum == "cancelled":
            orders.update_order_status(business_id=isletme_id, order_id=siparis.id,
                                       status="cancelled", note="Müşteri isteğiyle iptal")
            continue
        for durum in _AKIS[1:_AKIS.index(son_durum) + 1]:
            orders.update_order_status(business_id=isletme_id, order_id=siparis.id,
                                       status=durum)


def _zaman(deger):
    """Sonuç dosyasındaki "2026-12-16T14:16:54Z" -> saat dilimsiz UTC (eval/run.py save() gibi)."""
    return datetime.fromisoformat(deger.removesuffix("Z")) if deger else None


def _olcum_kaydi():
    """Ölçüm dosyası varsa eval_runs'a eval/run.py save() ile aynı alanlarla ekler."""
    if not OLCUM_DOSYASI.exists():
        return
    veri = json.loads(OLCUM_DOSYASI.read_text(encoding="utf-8"))
    ozet = veri["summary"]
    db.session.add(EvalRun(model_name=veri["model_name"], prompt_version=veri["prompt_version"],
                           case_count=ozet["cases"], repeats=ozet["repeats"], summary=ozet,
                           results=veri["results"], started_at=_zaman(veri.get("started_at")),
                           finished_at=_zaman(veri.get("finished_at"))))
    db.session.commit()


def _hesap(ad, rol):
    """Kullanıcıyı döndürür, yoksa kurar; aynı ad başka rolle alınmışsa hata verir."""
    kullanici = db.session.query(User).filter_by(username=ad).first()
    if kullanici is None:
        return create_user(ad, DEMO_SIFRE, rol)
    if kullanici.role != rol:
        raise SeedHatasi(f"'{ad}' kullanıcı adı başka bir rolle kayıtlı; demo hesabı kurulamadı.")
    return kullanici


def _isletme_kur(veri, kullanicilar, bugun, simdi):
    sahip = _hesap(veri["owner"], "owner")
    if db.session.query(Business.id).filter_by(owner_id=sahip.id).first() is not None:
        raise SeedHatasi(f"'{veri['owner']}' hesabının başka bir işletmesi var.")
    isletme = tenants.create_business(sahip, veri["name"], veri["slug"], veri["description"])
    for alan in ("tone", "working_hours", "never_rules", "routing_rules"):
        setattr(isletme, alan, veri[alan])
    urunler = {
        ad: products.create_product(business_id=isletme.id, name=ad, description=aciklama,
                                    unit_price_kurus=fiyat, unit_label=birim).id
        for ad, aciklama, fiyat, birim in veri["products"]
    }
    _kurallar(isletme.id, veri)
    for baslik, icerik in veri["knowledge"]:
        db.session.add(KnowledgeEntry(business_id=isletme.id, title=baslik, content=icerik))
    db.session.commit()
    _siparisler(isletme.id, veri, kullanicilar, urunler, bugun, simdi)
    return {"slug": isletme.slug, "owner": veri["owner"], "orders": len(veri["orders"])}


def seed(reset=False, bugun=None, simdi=None, ekle=False):
    """Demo verisini kurar; kurulan kayıtların özetini döndürür.

    reset=False iken veritabanında kullanıcı varsa SeedHatasi atar. ekle=True hiçbir
    şey silmez, yalnızca eksik örnek işletmeleri kurar.
    """
    if reset and ekle:
        raise SeedHatasi("--reset ve --ekle birlikte kullanılamaz.")
    bugun = bugun or date.today()
    simdi = simdi or datetime.now()
    if reset:
        db.drop_all()
    db.create_all()
    dolu = db.session.query(User.id).first() is not None
    if dolu and not ekle:
        raise SeedHatasi("Veritabanında kayıt var. Sıfırlayıp kurmak için --reset, "
                         "silmeden eksikleri eklemek için --ekle kullanın.")

    kayitli = {slug for (slug,) in db.session.query(Business.slug)}
    eksikler = [veri for veri in ISLETMELER if veri["slug"] not in kayitli]
    ozet = {"customers": list(MUSTERILER), "businesses": []}
    if eksikler:
        kullanicilar = {ad: _hesap(ad, "customer").id for ad in MUSTERILER}
        ozet["businesses"] = [_isletme_kur(veri, kullanicilar, bugun, simdi) for veri in eksikler]
    if not dolu:
        _olcum_kaydi()
    return ozet


def main(argv=None):
    parser = argparse.ArgumentParser(description="SupportDesk AI demo verisini kurar.")
    parser.add_argument("--reset", action="store_true",
                        help="Tüm tabloları silip demo verisini baştan kurar.")
    parser.add_argument("--ekle", action="store_true",
                        help="Hiçbir şey silmeden eksik örnek işletmeleri ekler.")
    args = parser.parse_args(argv)

    app = create_app()
    with app.app_context():
        try:
            ozet = seed(reset=args.reset, ekle=args.ekle)
        except SeedHatasi as hata:
            print(f"Hata: {hata}", file=sys.stderr)
            return 1
    if not ozet["businesses"]:
        print("Örnek işletmelerin hepsi zaten kurulu.")
    for isletme in ozet["businesses"]:
        print(f"/b/{isletme['slug']}: sahibi {isletme['owner']}, {isletme['orders']} sipariş")
    print(f"Müşteriler: {', '.join(ozet['customers'])}. Tüm şifreler: {DEMO_SIFRE}")
    print("Ayrıntı: docs/demo-accounts.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
