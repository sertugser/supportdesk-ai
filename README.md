# SupportDesk AI

[![Testler](https://github.com/sertugser/supportdesk-ai/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/sertugser/supportdesk-ai/actions/workflows/tests.yml)

**Çok işletmeli, araç kullanan yapay zekâ müşteri destek asistanı.** Her işletme kendi ürünlerini, siparişlerini, fiyat kurallarını ve SSS'lerini girer; müşterileri işletmenin sitesindeki sohbet düğmesinden soru sorar. Asistan sipariş durumunu veritabanından okur, fiyatı işletmenin kuralıyla **kodla** hesaplar, cevabı işletmenin bilgi kayıtlarından bulur ve çözemediği işi işletme sahibine destek kaydı olarak bırakır.

SENG 461 ders projesi · Flask + SQLite · saf HTML/CSS/JS + Bootstrap · Claude / Gemini (araç çağırma)

## Hangi problemi çözüyor?

Küçük işletmeler (3D baskı atölyesi, kırtasiye, matbaa...) aynı soruları tekrar tekrar cevaplar: "Siparişim nerede?", "500 kartvizit kaça olur?", "İade var mı?". Genel amaçlı bir sohbet botu bu sorulara ya cevap veremez ya da **uydurur**: olmayan bir kargo tarihi, yanlış bir fiyat.

SupportDesk AI'da modelin işi dili anlamak ve doğru aracı seçmektir; **bilgi her zaman işletmenin verisinden gelir**:

| Müşteri sorusu | Asistanın yaptığı |
|---|---|
| "PL-2612-0001 nerede?" | `get_order_status`: yalnızca bu müşterinin bu işletmedeki siparişini getirir |
| "120 gramlık PLA baskı kaça?" | `estimate_price`: işletmenin fiyat kuralıyla hesaplar, adımlarıyla birlikte |
| "Teslim süresi ne kadar?" | `search_knowledge`: işletmenin SSS kayıtlarında arar (BM25) |
| "Ürün kırık geldi, biriyle görüşmek istiyorum" | `create_ticket`: işletme sahibine destek kaydı açar |

## Özellikler

- **İşletmeye özel sohbet:** `/b/<slug>` sayfası ve başka bir siteye tek satırla eklenen gömülebilir sohbet düğmesi (`widget.js`).
- **İki örnek işletme sitesi:** `/demo/printlab-3d`, `/demo/kagit-kosesi`.
- **Araç kullanan ajan:** en fazla 5 tur, tekrar eden araç çağrısında durur, süre bütçesi var, her adım veritabanına yazılır.
- **İşletme paneli:** ürünler, siparişler ve sipariş durumu, bilgi ve SSS, fiyat kuralları (kaydetmeden canlı hesaplama), destek kayıtları, "Sitene ekle" kodu, değerlendirme sonuçları, işletme ayarları.
- **Müşteri sayfaları:** Siparişlerim, Sohbetlerim, kaldığı yerden devam.
- **Çok işletmeli veri ayrımı:** her sorgu işletme ve müşteri kimliğiyle filtrelenir; kimliği model değil sunucu verir.
- **Güvenlik:** şifre hash'i, CSRF, rol kontrolü, iframe (clickjacking) koruması, hız sınırı, günlük mesaj ve token limiti, güvenli log, prompt injection savunması ve saldırı testleri ([docs/security.md](docs/security.md)).

Sürümler ve değişiklikler: [CHANGELOG.md](CHANGELOG.md). Geliştirme süren işler için [açık issue'lara](https://github.com/sertugser/supportdesk-ai/issues) bakın.

## Ders kurallarına uyum

| Kural | Projede |
|---|---|
| Backend Flask veya FastAPI | Flask 3 (uygulama fabrikası, blueprint'ler) |
| Frontend yalnızca saf HTML/CSS/JS + Bootstrap | Jinja şablonları, yerel Bootstrap 5.3 kopyası, kütüphanesiz JS (`fetch`); başka CSS/JS kütüphanesi yok (testle denetleniyor) |
| Giriş, roller, veritabanı | Flask-Login, `owner` / `customer` rolleri, SQLAlchemy + SQLite |
| Her hesap kendi verisini görür | Servis katmanında zorunlu `business_id` / `customer_id` filtresi, izolasyon testleri |
| Yapay zekâ | Yerel araç çağırma ile ajan; Anthropic Claude ya da Google Gemini |
| Git en iyi uygulamaları | Korumalı `main`, issue → dal → PR, CODEOWNERS, PR şablonu, her PR'da GitHub Actions |

## Teknolojiler

| Katman | Kullanılan |
|---|---|
| Sunucu | Python 3.12, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF), Flask-Limiter |
| Veritabanı | SQLite (`instance/supportdesk.db`), yabancı anahtar kontrolü açık |
| Yapay zekâ | `anthropic` SDK (Claude Haiku 5.5) ya da Gemini'nin OpenAI uyumlu uç noktası; `rank-bm25` ile bilgi araması |
| Arayüz | Jinja2, Bootstrap 5.3.9 (yerel), saf JavaScript |
| Test ve CI | pytest (sahte LLM istemcisiyle), GitHub Actions |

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

Diğer ayarlar (limitler, ajan tur sayısı, süre bütçesi) `.env.example` içinde açıklamalıdır. Anahtar yoksa uygulama yine açılır; sohbet "yapay zekâ servisi şu an kullanılamıyor" der, uydurma cevap vermez.

> **Windows notu:** Akıllı Uygulama Denetimi açıksa SQLAlchemy'nin derlenmiş modülü engellenebilir (`DLL load failed ... _collections_cy`). Çözüm: `DISABLE_SQLALCHEMY_CEXT=1 pip install --force-reinstall --no-deps --no-binary sqlalchemy SQLAlchemy==2.1.10`

## Çalıştırma

```bash
python scripts/seed.py --reset      # demo verisi: iki işletme, hesaplar, siparişler
python run.py                       # http://127.0.0.1:5000
```

Demo hesapları ve verisi: [docs/demo-accounts.md](docs/demo-accounts.md) (tüm şifreler `demo12345`).

1. Ana sayfadan **PrintLab 3D** örnek sitesini açın, sağ alttaki sohbet düğmesine basın.
2. `ayse` olarak giriş yapın ve sorun: "PL-2612-0001 nerede?", "120 gram, 3 saatlik PLA baskı kaça olur?"
3. `printlab` olarak giriş yapıp panelden siparişin durumunu değiştirin; müşteri sohbette yeni durumu görür.

Diğer komutlar:

```bash
flask init-db                       # boş veritabanını kurar
flask drop-db                       # tüm tabloları siler (onay ister)
python scripts/demo_kontrol.py      # demo öncesi kontrol (--canli: modele tek istek)
python scripts/llm_dene.py          # seçili modelle araç çağırma denemesi (gerçek API kullanır)
python -m eval.run                  # 40 değerlendirme senaryosu ve metrikler (gerçek API kullanır, eval/README.md)
```

## Test

```bash
pytest
```

Testler gerçek yapay zekâ API'sine istek atmaz; sahte istemci kullanılır. Aynı testler her PR'da GitHub Actions'ta çalışır; CI ayrıca `flask init-db`, `seed.py --reset` ve `python run.py` + `/health` kontrollerini yapar.

## Mimari

Ayrıntı: [docs/architecture.md](docs/architecture.md) · Veri modeli: [docs/db-schema.md](docs/db-schema.md) · Kararlar: [docs/decisions/](docs/decisions/) · Prompt injection savunması: [docs/security.md](docs/security.md)

```
Tarayıcı (Bootstrap + saf JS) ──fetch──> Flask blueprint'leri ──> servis katmanı (business_id/customer_id filtresi) ──> SQLite
                                               │
                                               └──> ajan döngüsü ──> LLM istemcisi (Claude / Gemini)
                                                         │
                                                         └──> araç kayıt defteri ──> servis katmanı
```

Temel kural: **modele veri erişimi verilmez, araç verilir.** Araçlar işletme ve müşteri kimliğini oturumdan alır; model `business_id` gönderse bile şema doğrulamasında atılır.

## Bilinen sınırlar

- Proje yerelde çalışacak şekilde tasarlandı. Sohbet düğmesi aynı sunucudan sunulan sayfalarda (örnek siteler) giriş yapabilir; **farklı bir alan adındaki siteye gömmek** için oturum çerezinin `SameSite=None; Secure` olması ve HTTPS gerekir, bu kapsam dışındadır.
- Bir işletme sahibinin tek işletmesi olur.
- Model cevapları rastgelelik içerir; fiyat ve sipariş bilgisi araçtan geldiği için doğrudur, ama üslup ve araç seçimi değişebilir. Bunu ölçmek için `python -m eval.run --repeats 3` her senaryoyu birden çok kez çalıştırır; sonuçlar panelde Değerlendirme sayfasında görünür.

## Ekip

| Kişi | GitHub | Sorumluluk |
|---|---|---|
| Kişi 1 | [@HasanBasriEngin](https://github.com/HasanBasriEngin) | Backend: servis katmanı, sohbet API'si, çok sağlayıcılı LLM istemcisi, işletme paneli (ürün, sipariş), sınırlar ve hata yönetimi |
| Kişi 2 | [@SercanFurkan](https://github.com/SercanFurkan) | Yapay zekâ: araç çağırma denemesi, roller, CSRF ve işletme oluşturma, sistem talimatı, araç çerçevesi, ajan döngüsü, fiyat motoru ve bilgi arama |
| Kişi 3 | [@sertugser](https://github.com/sertugser) | Arayüz ve dokümantasyon: şablonlar, müşteri akışı, sohbet arayüzü, demo verisi, README |

İş planı ve ilerleme: [issue'lar](https://github.com/sertugser/supportdesk-ai/issues) ve [milestone'lar](https://github.com/sertugser/supportdesk-ai/milestones).
