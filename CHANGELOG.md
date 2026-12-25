# Değişiklik listesi

Projedeki önemli değişiklikler. Sürüm numaraları [Anlamsal Sürümleme](https://semver.org/lang/tr/) kurallarına uyar; her maddenin yanındaki numara ilgili PR'dır.

## [1.0.0]

Çok işletmeli, araç kullanan yapay zekâ müşteri destek asistanı.

### Eklenenler

**Altyapı**
- Flask uygulama fabrikası, blueprint'ler, ayar sınıfları ve `.env.example` (#19).
- SQLAlchemy veri modeli, SQLite'ta yabancı anahtar zorlaması, `flask init-db` / `drop-db` komutları ve ER diyagramı (#21, #22).
- Her PR'da testleri ve uygulamanın açılışını denetleyen GitHub Actions, CODEOWNERS ve PR şablonu (#18, #20).

**Hesaplar ve güvenlik**
- Kayıt, giriş, çıkış; güvenli yönlendirme (açık yönlendirme engeli) ve şifre hash'i (#23).
- `owner` / `customer` rolleri ve erişim kontrolü (#36).
- CSRF koruması (formlar ve `fetch`), oturum çerezi ayarları; yalnızca gömülebilir sohbet sayfası iframe'e izin verir (#37).
- Giriş/kayıt hız sınırı, günlük mesaj ve token limitleri (#29).
- Merkezi hata yönetimi, gizli bilgi sızdırmayan log ve araç hataları için ayrı log kategorisi (#28, #48).
- Servis katmanında zorunlu `business_id` / `customer_id` filtresi ve her servis fonksiyonu için izolasyon testleri (#24, #25, #30).

**Yapay zekâ asistanı**
- Çok sağlayıcılı LLM istemcisi: Anthropic Claude, Google Gemini, OpenRouter ve OpenAI uyumlu kendi sunucu (#31).
- Araç çağırma ölçümü ve model kararı (#35).
- İşletme verisiyle sistem talimatı (#39); şema doğrulayan, işletme ve müşteri kimliğini sunucudan veren araç kayıt defteri (#40).
- Ajan döngüsü: en fazla 5 tur, süre bütçesi, tekrar eden araç çağrısında durma, doğrulanmamış iddiaları düzeltme (#41, #42, #45).
- Araçlar: `get_order_status` (#26), `create_ticket` (#27), `estimate_price` ve `search_knowledge` (BM25) (#43).
- Fiyat aracı paneldeki ürünleri de kullanır; paketli üründe paket sayısıyla fiyat ("2 paket" = 1000 yaprak) (#46, #47, #52).
- Sohbet API'si ve konuşma kaydı (#32).
- Asistan ayarları: ton, çalışma saatleri, "asla yapma" kuralları, araçları aç/kapat (#69).
- Prompt injection savunması ve 15 saldırı senaryosu (#73).

**Müşteri tarafı**
- İşletmeye özel sohbet sayfası `/b/<slug>`, tek satırla başka siteye eklenen sohbet düğmesi (`widget.js`) ve iki örnek işletme sitesi (#51).
- Sohbet arayüzü: araç rozetleri, "yazıyor" durumu, hata olunca "Tekrar dene" (#53).
- Siparişlerim, Sohbetlerim ve eski bir sohbete kaldığı yerden devam (#54).
- Cevabın altında araçtan gelen kartlar: sipariş aşaması, fiyat hesabı, destek kaydı, bilgi kaynağı (#66).
- Yeni sohbette müşterinin kendi verisinden öneri soruları (#67) ve cevaplara 👍/👎 (#71).

**İşletme paneli**
- Ürün yönetimi (#33) ve sipariş yönetimi, sipariş durumu güncelleme (#34).
- Bilgi ve SSS yönetimi, asistanın göreceği sonuçlar için arama önizlemesi (#56).
- Fiyat kuralı ekranı ve kaydetmeden hesaplayan canlı deneme (#57).
- Destek kayıtları paneli ve menüde açık kayıt sayısı (#58).
- Destek kaydına yanıt: yapay zekâ taslak hazırlar, işletme sahibi düzeltip gönderir, müşteri "Destek kayıtlarım" sayfasında görür (#86).
- "Sitene ekle" sayfası: kopyalanabilir kod, canlı önizleme ve herkese açık deneme sayfası (#59).
- API anahtarları: işletme kendi sitesinin sunucusundan `POST /api/v1/ask` ile genel soru sorabilir; iptal, anahtar başına limit (#98).
- Değerlendirme sonuçları sayfası: metrikler, kategori ve senaryo tabloları, önceki çalıştırmayla karşılaştırma (#62).
- Konuşma geçmişi ve asistanın araç adımları (#70); cevaplanamayan sorular raporu (#72).

**Arayüz**
- Yerel Bootstrap 5.3 ile ortak sayfa düzeni, rol bazlı menü, hata sayfaları (#50).
- Telefon düzeni, favicon, "İçeriğe geç" bağlantısı ve erişilebilirlik etiketleri (#63).
- Ana sayfada "Bir soru nasıl cevaplanır?" akışı (#68).

**Test, değerlendirme ve demo**
- Demo verisi: `python scripts/seed.py --reset` ile iki işletme, üç müşteri, siparişler, fiyat kuralları ve SSS (#49).
- Ortak test fixture'ları, sahte LLM istemcisi ve testlerde ağ erişimi engeli; test süresi yaklaşık 3 dakikadan 45 saniyeye indi (#60).
- 40 senaryoluk değerlendirme seti (`eval/cases.json`); beklenen fiyatlar ve sipariş durumları testle fiyat motoruna ve demo verisine karşı doğrulanır (#61).
- Değerlendirmeyi gerçek modelle çalıştıran komut `python -m eval.run` ve metrikler (#74).
- Panel sayfalarında işletmeler arası izolasyon testleri (#75).
- Demo senaryosu, soru-cevap, yedek plan ve demo öncesi kontrol betiği `scripts/demo_kontrol.py` (#64).
- README, mimari dokümanı ve karar kaydı şablonu (#55).

### Düzeltmeler
- Fiyat kuralı adı başka bir ürüne yanlışlıkla eşleşmiyor (#47).
- Paketli üründe "2 paket" sorusuna 1 paketin fiyatı verilmiyor (#52).
- Paket notunda Türkçe ses uyumu: "500 yapraklık 2 paket" (#52).
- Tiresiz yazılan sipariş kodu da bulunuyor (#74).
- Değerlendirme sayfasında tekrarlı ölçümün deneme sayısı; işletme menüsünün tek satıra sığması (#76).

### Bilinen sınırlar
- Sipariş kodları her işletmede `PL-` önekiyle üretiliyor.
- Hız sınırı sayaçları bellekte tutulur; sunucu yeniden başlayınca sıfırlanır ve tek süreçte çalışır.
- Sohbet düğmesi aynı sunucudaki sayfalarda çalışır. Farklı bir alan adındaki siteye gömmek HTTPS ve `SameSite=None` çerez gerektirir; kapsam dışı.
- Bir işletme sahibinin tek işletmesi olur.
- Model cevapları rastgelelik içerir: fiyat ve sipariş bilgisi araçtan geldiği için doğrudur, ama üslup ve araç seçimi değişebilir.

[1.0.0]: https://github.com/sertugser/supportdesk-ai/releases/tag/v1.0.0
