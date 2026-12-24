"""Renk Atölyesi: bol verili örnek işletme (kişiye özel baskılı hediye). scripts/seed.py kurar.

Her şey uydurmadır. Diğer iki örnek işletme küçüktür; bu işletme asistanın çok
kayıt arasından doğru olanı bulduğunu göstermek için vardır. Tutarlar kuruştur.
"""

RENK_ATOLYESI = {
    "owner": "renkatolyesi",
    "name": "Renk Atölyesi",
    "slug": "renk-atolyesi",
    "description": "Kişiye özel baskılı hediye: kupa, tişört, kanvas tablo, albüm, davetiye.",
    "tone": "friendly",
    "working_hours": "Hafta içi 09:30-19:00, Cumartesi 10:00-17:00, Pazar kapalı",
    "never_rules": "İndirim sözü verme. Kesin teslim tarihi verme, tahmini süreyi söyle.",
    "routing_rules": "Hasarlı ya da yanlış ürün, iade ve 100 adet üstü siparişlerde destek kaydı aç.",
    "products": [
        ("Kanvas Tablo 30x40", "Ahşap şaseli, duvara hazır", 45000, "adet"),
        ("Kanvas Tablo 50x70", "Ahşap şaseli, duvara hazır", 75000, "adet"),
        ("Fotoğraf Albümü", "20 sayfa, sert kapak, 21x21 cm", 69000, "adet"),
        ("Sihirli Kupa", "Sıcak içecekle fotoğraf ortaya çıkar", 26000, "adet"),
        ("Çelik Termos", "500 ml, isim ya da logo baskılı", 42000, "adet"),
        ("Fotoğraflı Puzzle", "500 parça, kutulu", 38000, "adet"),
        ("Duvar Takvimi", "13 yaprak, A3", 29000, "adet"),
        ("Masa Takvimi", "13 yaprak, ayaklı", 17000, "adet"),
        ("Anahtarlık", "Çift yüz fotoğraf baskılı, akrilik", 9500, "adet"),
        ("Baskılı Yastık", "40x40 cm, iç dolgusu dahil", 34000, "adet"),
        ("Mouse Pad", "22x18 cm, kaymaz taban", 16000, "adet"),
        ("Ahşap Çerçeve", "A4, camlı", 22000, "adet"),
        ("Hediye Paketi", "Kutu, kurdele ve not kartı", 6000, "adet"),
    ],
    "rules": [
        {"name": "Kupa baskı", "rule_type": "per_unit", "adet": 18000},
        {"name": "Tişört baskı", "rule_type": "linear", "temel": 10000, "adet": 32000},
        {"name": "Fotoğraf baskı 10x15", "rule_type": "per_unit", "adet": 600, "asgari": 6000},
        {"name": "Davetiye", "rule_type": "linear", "temel": 25000, "adet": 900, "asgari": 70000},
        {"name": "Rozet", "rule_type": "per_unit", "adet": 1200, "asgari": 24000},
        {"name": "Sticker", "rule_type": "per_unit", "adet": 300, "asgari": 15000},
    ],
    "knowledge": [
        ("Hazırlanma süresi",
         "Kupa, tişört, anahtarlık ve mouse pad 1-2 iş gününde; kanvas tablo, yastık ve puzzle "
         "2-3 iş gününde; albüm, takvim ve davetiye 3-5 iş gününde hazırlanır. Kargo süresi buna "
         "dahil değildir."),
        ("Kargo süresi ve ücreti",
         "Kargo Türkiye içinde 1-3 iş günü sürer ve ücreti 90 TL'dir. 1.000 TL ve üzeri "
         "siparişlerde kargo ücretsizdir."),
        ("Acil sipariş",
         "Saat 12:00'ye kadar verilen kupa, tişört ve anahtarlık siparişleri 150 TL acil iş "
         "ücretiyle aynı gün hazırlanabilir. Yoğunluğa göre değişir, önce onay alınmalıdır."),
        ("Mağazadan teslim alma",
         "Siparişinizi atölyemizden ücretsiz teslim alabilirsiniz. Hazır olan sipariş 15 gün "
         "saklanır. Teslim alırken sipariş kodunuzu söylemeniz yeterlidir."),
        ("Yurt dışına gönderim",
         "Şu an yalnızca Türkiye içine gönderim yapıyoruz, yurt dışına kargo yoktur."),
        ("İade ve cayma hakkı",
         "Kişiye özel basılan ürünlerde beğenmeme nedeniyle iade yapılmaz. Baskısız ürünler "
         "(çerçeve, hediye paketi) açılmamışsa 14 gün içinde iade edilebilir."),
        ("Hatalı, kırık ya da yanlış ürün",
         "Ürün kırık, hatalı ya da yanlış geldiyse teslimden sonra 7 gün içinde bildirin. "
         "Ücretsiz yeniden basılır ya da para iadesi yapılır. Ürünün fotoğrafını saklayın."),
        ("Para iadesi ne zaman yatar",
         "Onaylanan iadeler 3 iş günü içinde bankaya iletilir. Karta yansıması bankaya göre "
         "3-10 gün sürebilir."),
        ("Sipariş iptali ve değişiklik",
         "Sipariş baskıya girmeden ücretsiz iptal edilebilir ya da değiştirilebilir. Durumu "
         "Basılıyor olduktan sonra iptal ve değişiklik yapılamaz."),
        ("Ödeme yöntemleri",
         "Kredi kartı, banka kartı ve havale kabul edilir. Atölyede nakit de ödenebilir. Kapıda "
         "ödeme yoktur."),
        ("Taksit",
         "Kredi kartına 1.500 TL ve üzeri siparişlerde 3 taksit yapılır."),
        ("Fatura",
         "Her siparişe e-fatura kesilir. Şirket adına fatura için unvan, vergi dairesi ve vergi "
         "numarası sipariş sırasında yazılmalıdır."),
        ("Fotoğraf kalitesi ve çözünürlük",
         "Kupa ve anahtarlık için en az 1000x1000 piksel, kanvas tablo için en az 3000x2000 piksel "
         "fotoğraf önerilir. WhatsApp'tan gelen fotoğraflar sıkıştığı için net çıkmayabilir."),
        ("Dosya türleri",
         "Fotoğraf için JPG ve PNG, logo ve tasarım için PDF, SVG ya da AI dosyası kabul edilir. "
         "Siparişten sonra işletme sizinle iletişime geçer ve fotoğrafınızı alır; sohbetten "
         "dosya gönderilemez."),
        ("Tasarım desteği",
         "Yazı ekleme ve kırpma ücretsizdir. Sıfırdan tasarım 300 TL'dir ve iki düzeltme hakkı "
         "içerir."),
        ("Baskı öncesi onay",
         "Her siparişte baskıdan önce önizleme hazırlanır. Siz onaylamadan baskıya başlanmaz."),
        ("Kupa yıkama ve bakım",
         "Standart kupalar bulaşık makinesinde yıkanabilir. Sihirli kupa elde yıkanmalıdır, "
         "makinede ve mikrodalgada kullanılmamalıdır."),
        ("Tişört bedenleri ve kumaş",
         "Tişörtler yüzde 100 pamuktur, S'den 3XL'e kadar beden vardır. Çocuk bedenleri 4-14 "
         "yaş arasıdır. Renkler: beyaz, siyah, lacivert, kırmızı ve gri."),
        ("Tişört yıkama talimatı",
         "Baskılı tişörtü ters çevirip 30 derecede yıkayın, baskının üstüne ütü yapmayın ve "
         "kurutma makinesine atmayın."),
        ("Kendi tişörtüme baskı",
         "Müşterinin getirdiği kıyafete baskı yapmıyoruz, çünkü kumaşa göre sonuç garanti "
         "edilemiyor."),
        ("Kanvas tablo özellikleri",
         "Kanvas tablolar pamuklu kumaşa basılır, 3 cm kalınlığında ahşap şaseye gerilir ve askı "
         "aparatıyla gelir. Tablonun rengi güneş görse de kolay solmaz, nemli bezle silinebilir."),
        ("Özel ölçü kanvas tablo",
         "30x40 ve 50x70 dışındaki tablo ölçüleri (ebat, boyut) özel sipariştir. En büyük ölçü 100x150 cm'dir, fiyatı "
         "ölçüye göre ayrıca verilir."),
        ("Albüm sayfa sayısı",
         "Fotoğraf albümü 20 sayfadır ve en çok 80 fotoğraf sığar. Her ek 10 sayfa 150 TL'dir, "
         "en fazla 60 sayfa yapılır."),
        ("Takvim başlangıç ayı",
         "Takvimler istediğiniz aydan başlatılabilir. Doğum günü gibi özel günler ücretsiz "
         "işaretlenir."),
        ("Davetiye seçenekleri",
         "Düğün, nişan, sünnet ve doğum günü davetiyesi basıyoruz. Kağıt 300 g mat kuşedir, zarf "
         "fiyata dahildir. 50 adetten az siparişte 50 adet ücreti (700 TL) alınır."),
        ("Toplu ve kurumsal sipariş",
         "100 adet ve üzeri siparişlerde özel teklif hazırlanır. Logolu kupa, termos ve tişört "
         "için şirketlere numune gönderilebilir."),
        ("Numune",
         "50 adet ve üzeri siparişlerde bir numune basılır. Numune ücreti siparişten düşülür."),
        ("Hediye paketi ve not",
         "Hediye paketinde kutu, kurdele ve el yazısı not kartı vardır. Hediye siparişlerinde "
         "pakete fiyat yazılmaz."),
        ("Hediyeyi başka adrese gönderme",
         "Sipariş doğrudan hediye edeceğiniz kişinin adresine gönderilebilir. Alıcının adı, "
         "telefonu ve adresi sipariş sırasında yazılmalıdır."),
        ("Telifli görseller, karakterler ve takım logoları",
         "Dizi, film ve çizgi film karakterleri ile futbol takımı ve kulüp logoları telifli ya da "
         "lisanslıdır; izin belgesi olmadan basmıyoruz."),
        ("Fotoğraflarım güvende mi",
         "Yüklediğiniz fotoğraflar yalnızca siparişiniz için kullanılır, kimseyle paylaşılmaz ve "
         "teslimden 30 gün sonra silinir."),
        ("Adres, otopark ve ulaşım",
         "Atölyemiz Örnek Mahallesi, Sanat Sokak No: 8'dedir. Metro durağına 5 dakika yürüme "
         "mesafesindedir. Binanın önünde müşteri otoparkı vardır."),
    ],
    # (müşteri, kalemler, son durum, tahmini teslim günü farkı)
    "orders": [
        ("ayse", [("Sihirli Kupa", 2, None), ("Hediye Paketi", 1, None)], "shipped", 1),
        ("mehmet", [("Kanvas Tablo 50x70", 1, None)], "printing", 3),
        ("zeynep", [("Fotoğraf Albümü", 1, None)], "preparing", 6),
        ("elif", [("Davetiye: düğün, 150 adet", 1, 160000)], "printing", 4),
        ("can", [("Tişört baskı: takım forması", 12, 32000)], "shipped", 1),
        ("deniz", [("Çelik Termos", 1, None)], "delivered", -2),
        ("ayse", [("Baskılı Yastık", 1, None)], "delivered", -6),
        ("burak", [("Fotoğraflı Puzzle", 1, None), ("Hediye Paketi", 1, None)], "preparing", 4),
        ("selin", [("Masa Takvimi", 5, None)], "printing", 3),
        ("mehmet", [("Kupa baskı: ofis logolu", 20, 18000)], "delivered", -4),
        ("elif", [("Ahşap Çerçeve", 2, None)], "delivered", -8),
        ("can", [("Mouse Pad", 3, None)], "preparing", 3),
        ("deniz", [("Kanvas Tablo 30x40", 2, None)], "printing", 2),
        ("zeynep", [("Anahtarlık", 4, None)], "shipped", 2),
        ("burak", [("Sticker: kavanoz etiketi, 200 adet", 1, 60000)], "delivered", -3),
        ("selin", [("Fotoğraf baskı 10x15: 80 adet", 1, 48000)], "delivered", -1),
        ("ayse", [("Duvar Takvimi", 1, None)], "preparing", 5),
        ("elif", [("Rozet: kulüp tanıtımı, 50 adet", 1, 60000)], "cancelled", None),
        ("can", [("Sihirli Kupa", 1, None)], "delivered", -7),
        ("mehmet", [("Fotoğraflı Puzzle", 1, None)], "cancelled", None),
        ("deniz", [("Baskılı Yastık", 2, None)], "preparing", 4),
        ("burak", [("Tişört baskı: doğum günü", 1, 42000)], "printing", 1),
        ("selin", [("Kanvas Tablo 50x70", 1, None), ("Hediye Paketi", 1, None)], "shipped", 1),
        ("zeynep", [("Çelik Termos", 2, None)], "delivered", -5),
        ("elif", [("Fotoğraf Albümü", 1, None)], "preparing", 6),
        ("can", [("Davetiye: doğum günü, 50 adet", 1, 70000)], "delivered", -9),
        ("deniz", [("Anahtarlık", 10, None)], "printing", 2),
        ("burak", [("Ahşap Çerçeve", 1, None)], "shipped", 1),
        ("selin", [("Mouse Pad", 1, None)], "cancelled", None),
        ("zeynep", [("Kupa baskı: anneler günü", 2, 18000)], "printing", 2),
    ],
}
