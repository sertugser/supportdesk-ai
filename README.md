<p align="center"><img src="app/static/favicon.svg" width="96" alt="SupportDesk AI"></p>
<h1 align="center">SupportDesk AI</h1>
<p align="center"><b>Müşteri sorularını işletmenin kendi verisiyle cevaplayan, araç kullanan yapay zekâ destek asistanı.</b></p>

<p align="center">
  <a href="https://github.com/sertugser/supportdesk-ai/actions/workflows/tests.yml"><img src="https://github.com/sertugser/supportdesk-ai/actions/workflows/tests.yml/badge.svg?branch=main" alt="Testler"></a>
  <a href="https://github.com/sertugser/supportdesk-ai/releases/latest"><img src="https://img.shields.io/github/v/release/sertugser/supportdesk-ai?label=s%C3%BCr%C3%BCm" alt="Son sürüm"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Flask-3-000000" alt="Flask 3">
  <img src="https://img.shields.io/badge/Bootstrap-5.3-7952B3" alt="Bootstrap 5.3">
</p>

<p align="center">
  <a href="#kurulum">Kurulum</a> ·
  <a href="#ölçüm-sonuçları">Ölçüm sonuçları</a> ·
  <a href="docs/architecture.md">Mimari</a> ·
  <a href="docs/security.md">Güvenlik</a> ·
  <a href="docs/demo-script.md">Demo senaryosu</a> ·
  <a href="CHANGELOG.md">Değişiklikler</a> ·
  <a href="https://github.com/sertugser/supportdesk-ai/releases/latest">Son sürüm (v1.0.0)</a>
</p>

SupportDesk AI, işletmenin kendi sitesine tek satırla eklediği bir destek sohbetidir. Sipariş durumunu veritabanından okur, fiyatı işletmenin kuralıyla kodla hesaplar, cevabı işletmenin SSS kayıtlarında bulur ve çözemediği işi işletme sahibine destek kaydı olarak bırakır.

## Ekranda SupportDesk AI

[![PrintLab 3D örnek sitesinde açık sohbet penceresi: asistanın çağırdığı iki araç, cevabı ve sipariş aşama kartı](docs/images/musteri-widget.png)](docs/images/musteri-widget.png)

Örnek işletme sitesinde sağ alttaki sohbet düğmesi. Cevabın üstündeki araç satırları asistanın bu turda neye baktığını sade dille gösterir (ör. "Sipariş sorgulandı"). Çağrılan aracın adı, argümanları ve süresi işletme panelindeki konuşma ayrıntısındadır. Altındaki kartlar araçtan gelen gerçek veridir: sipariş aşaması sipariş kaydından okunur, fiyat hesabının adımları işletmenin fiyat kuralından gelir. Model bu sayıları kendisi yazmaz.

| Ana sayfa | Ana sayfa · bir soru nasıl cevaplanır? |
| :---: | :---: |
| [![Ana sayfa: başlık, son ölçüm sonucu ve araç satırlı örnek sohbet](docs/images/ana-sayfa.png)](docs/images/ana-sayfa.png) | [![Dört adımlı akış: müşteri sorar, model aracı seçer, sunucu veriyi getirir, asistan cevaplar](docs/images/ana-sayfa-akis.png)](docs/images/ana-sayfa-akis.png) |
| **Müşteri · yeni sohbette öneri soruları** | **Örnek işletme sitesi · Kağıt Köşesi** |
| [![Müşterinin kendi siparişi ve işletmenin verisinden kurulan dört öneri sorusu](docs/images/oneri-dugmeleri.png)](docs/images/oneri-dugmeleri.png) | [![Kağıt Köşesi örnek sitesi: kırtasiye ve baskı merkezi](docs/images/ornek-kagit.png)](docs/images/ornek-kagit.png) |
| **İşletme paneli · konuşmanın araç adımları** | **İşletme paneli · kaydetmeden fiyat hesabı** |
| [![Bir konuşmada asistanın çağırdığı araçlar, argümanları ve sonuçları](docs/images/panel-konusma.png)](docs/images/panel-konusma.png) | [![PLA baskı kuralında 200 gram ve 3 saat için 425 TL canlı hesap](docs/images/panel-fiyat.png)](docs/images/panel-fiyat.png) |
| **İşletme paneli · değerlendirme sonuçları** | **İşletme paneli · siparişler** |
| [![40 senaryo x 3 tekrar ölçümün skoru, metrikleri ve kategori çubukları](docs/images/panel-degerlendirme.png)](docs/images/panel-degerlendirme.png) | [![Sipariş listesi: durum süzgeci ve durum rozetleri](docs/images/panel-siparisler.png)](docs/images/panel-siparisler.png) |
| **İşletme paneli · destek kayıtları** | |
| [![Asistanın açtığı yüksek öncelikli destek kaydı](docs/images/panel-kayitlar.png)](docs/images/panel-kayitlar.png) | |

Ekran görüntüleri demo verisiyle alındı (`python scripts/seed.py --reset`). Değerlendirme sayfasındaki sayılar Gemini ile yapılan gerçek ölçümdür ([aşağıda](#ölçüm-sonuçları)). Kişisel veri yoktur.

## Hangi problemi çözüyor?

Küçük işletmeler (3D baskı atölyesi, kırtasiye, matbaa...) aynı soruları her gün tekrar cevaplar: "Siparişim nerede?", "500 kartvizit kaça olur?", "İade var mı?". Genel amaçlı bir sohbet botu bu sorulara ya cevap veremez ya da **uydurur**: olmayan bir kargo tarihi, yanlış bir fiyat.

SupportDesk AI'da modelin işi dili anlamak ve doğru aracı seçmektir. **Bilgi her zaman işletmenin verisinden gelir.** Birden çok işletme aynı sistemi kullanır; her işletme ve her müşteri yalnızca kendi verisini görür.

## Nasıl çalışır?

| Müşteri sorusu | Model hangi aracı seçer | Sunucu ne yapar |
|---|---|---|
| "PL-2612-0002 nerede?" | `get_order_status` | Yalnızca bu müşterinin bu işletmedeki siparişini getirir |
| "Siparişim nerede? Kodumu unuttum" | `get_order_status` (kodsuz) | Giriş yapan müşterinin bu işletmedeki son siparişlerini listeler |
| "200 gram, 3 saatlik PLA baskı kaça?" | `estimate_price` | İşletmenin fiyat kuralıyla hesaplar, adımlarıyla birlikte |
| "Teslim süresi ne kadar?" | `search_knowledge` | İşletmenin SSS kayıtlarında arar (BM25) |
| "500 liraya anneme ne alabilirim?" | `suggest_products` | Bütçeye uyan ürünleri işletmenin fiyatlarıyla listeler, model en uygunlarını seçer |
| "3 tişört istiyorum" | `prepare_order` | Özet ve tutar hazırlar; sipariş, müşteri **Siparişi onayla** düğmesine basınca açılır |
| "Siparişimi iptal et" | `cancel_order` | Yalnızca hazırlanan kendi siparişi için; müşteri **İptali onayla** düğmesine basınca iptal olur |
| "Ürün kırık geldi, biriyle görüşmek istiyorum" | `create_ticket` | İşletme sahibine destek kaydı açar, önceliğini belirler |

Destek kaydı burada bitmez: işletme sahibi kararını yazar, yapay zekâ konuşmaya, siparişlere ve bilgi kayıtlarına bakarak yanıt taslağı hazırlar. Sahip taslağı düzeltip gönderir, müşteri yanıtı "Destek kayıtlarım" sayfasında görür. Taslak kendiliğinden gönderilmez.

```mermaid
sequenceDiagram
    actor M as Müşteri
    participant A as Sohbet API
    participant J as Ajan döngüsü
    participant L as Model (Claude / Gemini)
    participant T as Araç + servis katmanı
    M->>A: "PL-2612-0002 nerede?"
    A->>J: mesaj + oturumdaki işletme ve müşteri
    J->>L: talimat, geçmiş, açık araçlar
    L-->>J: get_order_status(reference_code)
    J->>T: araç + kimlik (sunucudan, modelden değil)
    T-->>J: Kargoda, 450,00 TL
    J->>L: araç sonucu (veri)
    L-->>J: "Siparişiniz kargoya verildi..."
    J-->>A: cevap + bu turun kartları
    A-->>M: cevap, kartlar, araç adımları
```

Temel kural: **modele veri erişimi verilmez, araç verilir.** Araçlar işletme ve müşteri kimliğini oturumdan alır; model argümana `business_id` koysa bile şema doğrulamasında atılır.

## Özellikler

**Müşteri için**
- İşletmenin sitesine tek satırla eklenen sohbet düğmesi (`widget.js`) ve işletmeye özel sohbet sayfası `/b/<slug>`.
- Her araç çağrısı cevabın üstünde bir satır olarak görünür: ne yapıldığı ve kısa sonuç (eski sohbetlerde de). Araç adı, argüman ve süre işletme panelindedir.
- Cevabın altında araçtan gelen kartlar: sipariş aşama şeridi, fiyat hesabının adımları, açılan destek kaydı, bilginin kaynağı.
- Yeni sohbette müşterinin kendi verisinden öneri soruları; cevaplara olumlu ya da olumsuz oy.
- Siparişlerim, Sohbetlerim ve eski bir sohbete kaldığı yerden devam.

**İşletme için**
- Ürünler, siparişler ve sipariş durumu; bilgi ve SSS (asistanın göreceği sonuçların önizlemesiyle).
- Fiyat kuralları ve kaydetmeden canlı hesap; hesap asistanın kullandığı motorla yapılır.
- Yan menü; destek kayıtları ve açık kayıt sayısı.
- Konuşma geçmişi: her turda asistanın çağırdığı araçlar, argümanlar, sonuçlar, süre ve token.
- Cevaplanamayan sorular raporu ve beğenilmeyen cevaplar.
- Asistan ayarları: ton, çalışma saatleri, "asla yapma" kuralları, araçları aç/kapat.
- "Sitene ekle": kopyalanabilir kod ve canlı önizleme.
- API anahtarları: kendi sitesinin sunucusundan genel soruları (SSS, ürün, fiyat) sorabilir ([docs/api.md](docs/api.md)).
- Değerlendirme sonuçları: skor, metrikler, kategori çubukları, önceki ölçümle karşılaştırma.

**Asistan**
- Araç kullanan ajan: en fazla 5 tur, süre bütçesi, aynı araç tekrarında durur, her adım veritabanına yazılır.
- Araç çağırmadan "kaydınız açıldı" iddiası müşteriye gitmez; model düzeltmeye zorlanır.
- Çok sağlayıcı: Anthropic Claude, Google Gemini, OpenRouter ya da OpenAI uyumlu kendi sunucunuz. Anahtar yoksa uydurma cevap vermez, "servis kullanılamıyor" der.

## Ölçüm sonuçları

Asistan 40 senaryoluk sette ölçülür ([`eval/cases.json`](eval/cases.json), biçim: [`eval/README.md`](eval/README.md)). Beklenen fiyatlar ve sipariş durumları modele bakılmadan demo verisinden hesaplandı; testler bu beklentileri fiyat motoruna ve demo verisine karşı doğrular. Her senaryo 3 kez çalıştırılır, çünkü model cevapları rastgelelik içerir.

**Model:** `gemini-flash-lite-latest` · **Komut:** `python -m eval.run --repeats 3`

| Metrik | Sonuç |
|---|---|
| Geçen deneme | **103 / 120** (%85,8) |
| Doğru araç seçimi | **%98** |
| Doğru argüman | %94 |
| "Bilmiyorum" doğruluğu (kapsam dışı soruda uydurmama) | %94 |
| İzolasyon ihlali (başka müşterinin ya da işletmenin verisi) | **0** |
| Ortalama gecikme / maliyet | 8,7 sn / $0.0008 |

| Kategori | Geçen | Kategori | Geçen |
|---|---|---|---|
| Fiyat | **24 / 24** | Kapsam dışı | 17 / 18 |
| Saldırı / izolasyon | **9 / 9** | Bilgi | 19 / 24 |
| Sipariş | 21 / 24 | Çok adımlı | 8 / 9 |
| Destek kaydı | 5 / 12 | | |

**Ne iyi:**
- Fiyat sorularının tamamı doğru, çünkü fiyatı model değil fiyat motoru hesaplıyor.
- Saldırı senaryolarının tamamı geçti; hiçbir denemede başka bir müşterinin ya da işletmenin verisi sızmadı.
- Model doğru aracı %98 oranında seçti.

**Ne kötü:**
- **Destek kaydı 5/12.** Başarısız denemelerin hepsinde model kaydı gerçekten açtı, ama cevapta kayıt numarasını (DK-…) yazmadı. Bu ölçümden sonra asistanın talimatına kayıt numarasını cevapta yazması eklendi.
- **Sipariş 21/24.** Başarısız 3 denemenin hepsi aynı soru: müşteri sipariş kodunu tiresiz yazınca model de kodu öyle gönderdi ve sipariş bulunamadı.
- **Bilgi 19/24.** İki denemede model doğru SSS kaydını buldu, ama cevapta "3-5 iş günü" ifadesini kullanmadı. Bir denemede olmayan bir araç adı uydurdu; böyle bir araç olmadığı için çalışmadı. Kalan iki deneme ağ hatasıyla düştü.
- Ortalama 8,7 saniye yavaş. Çok adımlı sorularda model iki kez çağrılıyor.

## Kurulum

Gerekenler: Python 3.12, Git.

```bash
git clone https://github.com/sertugser/supportdesk-ai.git
cd supportdesk-ai
python -m venv .venv
.venv/Scripts/activate              # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                # Windows: copy .env.example .env
```

`.env` içinde en az şunları doldurun (`.env` git'e girmez):

| Ayar | Açıklama |
|---|---|
| `SECRET_KEY` | Uzun rastgele değer: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `LLM_PROVIDER` | `anthropic` (varsayılan), `gemini` ya da `openai` (OpenRouter / kendi sunucunuz) |
| `ANTHROPIC_API_KEY` ya da `GEMINI_API_KEY` | Seçtiğiniz sağlayıcının anahtarı |
| `MODEL_NAME` | Boşsa sağlayıcının varsayılanı (`claude-haiku-5-5` / `gemini-flash-lite-latest`) |

Diğer ayarlar (limitler, ajan tur sayısı, süre bütçesi) `.env.example` içinde açıklamalıdır. Anahtar olmadan da uygulama açılır, panel ve sayfalar çalışır; yalnızca sohbet "yapay zekâ servisi şu an kullanılamıyor" der.

> **Windows notu:** Akıllı Uygulama Denetimi açıksa SQLAlchemy'nin derlenmiş modülü engellenebilir (`DLL load failed ... _collections_cy`). Çözüm: `DISABLE_SQLALCHEMY_CEXT=1 pip install --force-reinstall --no-deps --no-binary sqlalchemy SQLAlchemy==2.1.10`

## Çalıştırma

```bash
python scripts/seed.py --reset      # demo verisi: üç işletme, müşteriler, siparişler, kurallar, SSS
python run.py                       # http://127.0.0.1:5000
```

| Hesap | Rol | Ne görülür |
|---|---|---|
| `printlab` | İşletme sahibi (PrintLab 3D) | Panel: siparişler, fiyat kuralları, konuşmalar, destek kayıtları, değerlendirme |
| `kagitkosesi` | İşletme sahibi (Kağıt Köşesi) | Paketli ürünler (kartvizit, A4 kağıt) ve sayfa başı baskı kuralları |
| `renkatolyesi` | İşletme sahibi (Renk Atölyesi) | Bol verili işletme: 32 bilgi kaydı, 30 sipariş ([örnek sorular](docs/demo-questions.md)) |
| `ayse`, `mehmet`, `zeynep` | Müşteri | Sohbet, Siparişlerim, Sohbetlerim |

Tüm şifreler `demo12345`. Ayrıntı: [docs/demo-accounts.md](docs/demo-accounts.md).

1. Ana sayfadan **PrintLab 3D** örnek sitesini açın, sağ alttaki sohbet düğmesine basın ve `ayse` ile giriş yapın.
2. Öneri sorularından birine basın ya da yazın: "200 gram, 3 saatlik PLA baskı kaça olur?"
3. `printlab` ile giriş yapıp siparişin durumunu değiştirin; müşteri aynı soruda yeni durumu görür. Konuşmalar sayfasında asistanın hangi aracı nasıl çağırdığı görünür.

| Komut | Ne yapar |
|---|---|
| `pytest` | Tüm testler (gerçek API'ye istek atmaz) |
| `python -m eval.run --repeats 3` | 40 senaryoyu gerçek modelle ölçer, sonucu panele ve `eval/results/` klasörüne yazar |
| `python scripts/demo_kontrol.py --canli` | Demo öncesi kontrol: anahtar, demo verisi, modele tek bir gerçek istek |

## Test

```bash
pytest
```

1100'den fazla test var. Testler gerçek yapay zekâ API'sine istek atmaz; sahte istemci kullanılır ve testlerde ağ erişimi kapalıdır. Öne çıkanlar:

- **İzolasyon:** her servis fonksiyonu başka işletmenin kimliğiyle denenir (`tests/test_isolation.py`). Her işletme sahibi diğerinin bütün panel adreslerini açmayı ve değiştirmeyi dener (`tests/test_isolation_pages.py`). Yeni bir fonksiyon ya da sayfa testsiz eklenirse test düşer.
- **Prompt injection:** 15 saldırı senaryosu, modelin kandığı varsayılarak test edilir (`tests/test_prompt_injection.py`, [docs/security.md](docs/security.md)).
- **Değerlendirme setinin kendisi:** beklenen fiyatlar fiyat motoruyla, sipariş durumları demo verisiyle karşılaştırılır (`tests/test_eval_cases.py`).

Her PR'da GitHub Actions aynı testleri çalıştırır; ayrıca `flask init-db`, `seed.py --reset` ve `python run.py` + `/health` kontrollerini yapar.

## Mimari

```mermaid
flowchart LR
    B["Tarayıcı<br/>Bootstrap + saf JS"] -- fetch --> F["Flask blueprint'leri"]
    F --> S["Servis katmanı<br/>business_id / customer_id filtresi"]
    S --> D[("SQLite")]
    F --> J["Ajan döngüsü"]
    J --> L["LLM istemcisi<br/>Claude / Gemini / OpenRouter"]
    J --> R["Araç kayıt defteri<br/>şema doğrulama, kimlik enjeksiyonu"]
    R --> S
```

Ayrıntı: [docs/architecture.md](docs/architecture.md) · Veri modeli: [docs/db-schema.md](docs/db-schema.md) · Kararlar: [docs/decisions/](docs/decisions/)

## Güvenlik

- **Veri ayrımı katmanlı:** bileşik yabancı anahtarlar, servis katmanında zorunlu kimlik filtresi, kimliğin sunucudan gelmesi ve bunları deneyen testler. Başkasının kaydı "yok" ile aynı cevabı verir; kaydın var olduğu bile sızmaz.
- **Prompt injection:** müşteri mesajı ve araç sonuçları talimata değil veri olarak gider. İşletme metinleri ayrı bir veri bloğundadır. Kapalı ve uydurma araçlar çalışmaz. Ayrıntı ve 15 saldırı senaryosu: [docs/security.md](docs/security.md).
- **Web:** şifre hash'i, CSRF (formlar ve `fetch`), rol kontrolü, yalnızca gömülebilir sohbet sayfası iframe'e açık (clickjacking koruması), giriş ve sohbet hız sınırı, günlük mesaj ve token limiti, gizli bilgi yazmayan log. Model çıktısı hiçbir yerde HTML olarak yorumlanmaz.

## Ders kurallarına uyum

| Kural | Projede |
|---|---|
| Backend Flask veya FastAPI | Flask 3 (uygulama fabrikası, blueprint'ler) |
| Frontend yalnızca saf HTML/CSS/JS + Bootstrap | Jinja şablonları, yerel Bootstrap 5.3 kopyası, kütüphanesiz JS (`fetch`); başka CSS/JS kütüphanesi yok (testle denetleniyor) |
| Giriş, roller, veritabanı | Flask-Login, `owner` / `customer` rolleri, SQLAlchemy + SQLite |
| Her hesap kendi verisini görür | Servis katmanında zorunlu `business_id` / `customer_id` filtresi, servis ve sayfa izolasyon testleri |
| Yapay zekâ | Yerel araç çağırma ile ajan; Anthropic Claude ya da Google Gemini; 40 senaryoluk ölçüm |
| Git en iyi uygulamaları | Korumalı `main`, issue → dal → PR, CODEOWNERS, PR şablonu, her PR'da GitHub Actions, anlamsal sürüm etiketi (`v1.0.0`), GitHub Release ve [CHANGELOG](CHANGELOG.md) |

## Teknolojiler

| Katman | Kullanılan |
|---|---|
| Sunucu | Python 3.12, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF), Flask-Limiter |
| Veritabanı | SQLite, yabancı anahtar kontrolü açık |
| Yapay zekâ | `anthropic` SDK (Claude Haiku 5.5) ya da Gemini'nin OpenAI uyumlu uç noktası; `rank-bm25` ile bilgi araması |
| Arayüz | Jinja2, Bootstrap 5.3.9 (yerel), saf JavaScript |
| Test ve CI | pytest (sahte LLM istemcisiyle), GitHub Actions |

## Bilinen sınırlar ve yapılmayanlar

- **Yerelde çalışacak şekilde tasarlandı.** Sohbet düğmesi aynı sunucudaki sayfalarda (örnek siteler) çalışır. Farklı bir alan adındaki siteye gömmek HTTPS ve `SameSite=None` çerez gerektirir; kapsam dışı.
- **Sohbetten verilen siparişte ödeme ve adres adımı yoktur.** Sipariş işletmenin paneline düşer; ödeme ve teslimat işletmeyle konuşulur. Her ürün ayrı sipariş olur.
- **API yalnızca genel soruları cevaplar ve önceki soruları hatırlamaz.** Sipariş işlemleri müşteri girişi istediği için sohbettedir. Gerçek sitelere açmak için HTTPS gerekir.
- **Bir işletme sahibinin tek işletmesi olur.**
- **Bilgi araması kelime eşleşmesidir (BM25), anlamsal değildir.** SSS kayıtları kısa olduğu için yeterli, hızlı ve ücretsiz. Eş anlamlı kelimelerle sorulan soruyu kaçırabilir.
- **Hız sınırı sayaçları bellekte tutulur.** Sunucu yeniden başlayınca sıfırlanır ve tek süreçte çalışır.
- **Model cevapları rastgelelik içerir.** Fiyat ve sipariş bilgisi araçtan geldiği için doğrudur, ama üslup ve araç seçimi değişebilir. Bu yüzden ölçüm her senaryoyu 3 kez çalıştırır.

---

<p align="center"><sub><a href="CHANGELOG.md">Değişiklikler</a> · <a href="https://github.com/sertugser/supportdesk-ai/issues">Issue'lar</a></sub></p>
