# Mimari

SupportDesk AI tek bir Flask uygulamasıdır. Birden fazla işletme aynı veritabanını kullanır; veri ayrımı katmanlarla sağlanır. Modelin işi dili anlamak ve doğru aracı seçmektir; sipariş, fiyat ve işletme bilgisi her zaman koddan ve veritabanından gelir.

## Bileşenler

```mermaid
flowchart LR
    subgraph Tarayici["Tarayıcı"]
        W["Örnek site + widget.js"]
        C["Sohbet sayfası + chat.js"]
        P["İşletme paneli"]
    end
    subgraph Flask["Flask uygulaması"]
        BP["Blueprint'ler<br/>auth, customer, chat (API), owner_*"]
        SV["Servis katmanı<br/>business_id / customer_id filtresi"]
        AG["Ajan döngüsü<br/>loop.py"]
        PR["Sistem talimatı<br/>prompt.py"]
        RG["Araç kayıt defteri<br/>registry.py"]
        TL["Araçlar<br/>sipariş, fiyat, bilgi, destek kaydı"]
        LLM["LLM istemcisi<br/>llm.py"]
    end
    DB[("SQLite")]
    API["Claude / Gemini API"]

    W -- iframe --> C
    C -- "fetch + CSRF" --> BP
    P --> BP
    BP --> SV
    BP --> AG
    AG --> PR
    AG --> LLM --> API
    AG --> RG --> TL --> SV
    SV --> DB
```

## Klasör yapısı

```
app/
├── __init__.py          # create_app(): eklentiler, blueprint'ler, hata ve güvenlik başlıkları
├── config.py            # tüm ayarlar ortam değişkenlerinden (.env)
├── extensions.py        # db, login_manager, csrf, limiter; SQLite PRAGMA foreign_keys=ON
├── models/              # 16 tablo, docs/db-schema.md
├── blueprints/
│   ├── auth.py          # kayıt, giriş, çıkış
│   ├── main.py          # ana sayfa, /health, /me
│   ├── customer.py      # /b/<slug>, /b/<slug>/embed, /me/orders, /me/chats, /me/tickets, /demo/<slug>
│   ├── chat.py          # POST /api/b/<slug>/chat, /confirm (sipariş ve iptal onayı), /feedback
│   ├── public_api.py    # POST /api/v1/ask, API anahtarıyla (docs/api.md)
│   └── owner_*.py       # işletme paneli
├── services/            # veriye erişimin tek yolu; her fonksiyon kimlik parametresi ister
├── agent/
│   ├── llm.py           # sağlayıcıdan bağımsız istemci (anthropic, gemini, openai uyumlu)
│   ├── prompt.py        # sabit çekirdek talimat + etiketli işletme veri bloğu, PROMPT_VERSION
│   ├── loop.py          # run_agent(): araç döngüsü ve güvenlik sınırları
│   ├── public.py        # API soruları: müşterisiz, yalnızca genel araçlar
│   ├── draft.py         # destek kaydına yanıt taslağı; araçsız, göndermez
│   └── tools/           # registry + get_order_status, estimate_price, search_knowledge, create_ticket,
│                        # suggest_products, prepare_order, cancel_order
├── roles.py, security.py, errors.py
├── templates/           # Jinja; base.html, customer/, owner/, demo/, errors/
└── static/              # bootstrap/ (yerel), css/ (app.css ortak, ana-sayfa.css, ornek-site.css), js/chat.js, js/widget.js
scripts/                 # seed.py (demo verisi), llm_dene.py (model denemesi)
tests/                   # pytest; gerçek API'ye istek atmaz
docs/                    # bu belge, veri modeli, kararlar, demo hesapları
```

## Bir sohbet mesajının yolu

```mermaid
sequenceDiagram
    participant M as Müşteri (chat.js)
    participant A as POST /api/b/{slug}/chat
    participant L as run_agent
    participant G as LLM
    participant T as Araç
    participant S as Servis katmanı

    M->>A: {"message", "conversation_id"} + X-CSRFToken
    A->>A: giriş, rol=customer, hız sınırı, günlük mesaj/token limiti
    A->>S: müşteri mesajını kaydet (konuşma yoksa aç)
    A->>L: run_agent(işletme, müşteri, konuşma, mesaj)
    loop en fazla 5 tur, süre bütçesi içinde
        L->>G: talimat + geçmiş + açık araçlar
        G-->>L: metin ya da araç isteği
        L->>T: şema doğrulaması, kimlikler oturumdan
        T->>S: business_id / customer_id ile sorgu
        S-->>T: veri ya da "bulunamadı"
        T-->>L: {"ok", "data", "message"}
    end
    L-->>A: cevap, kullanılan araçlar (her adım messages tablosunda)
    A-->>M: {"ok": true, "data": {"answer", "tools_used", "conversation_id"}}
    M->>M: balon textContent ile eklenir, araç satırları ve kartlar gösterilir
```

## Ajan

- **Yerel araç çağırma** kullanılır; karar ve ölçüm: [decisions/001-tool-calling.md](decisions/001-tool-calling.md).
- **Sınırlar:** en fazla `AGENT_MAX_TURNS` (5) model çağrısı, toplam `AGENT_TIME_BUDGET_S` (25 sn). Aynı araç aynı argümanla ikinci kez istenirse döngü durur. Araç hatası modele bir kez geri verilir, tekrarlarsa güvenli bir mesajla biter.
- **Talimat:** sabit çekirdek kurallar (fiyatı hesaplama, uydurma, bilmiyorsan söyle) ve işletmenin yazdığı metinler ayrı tutulur. İşletme metinleri "veri" olarak etiketlenmiş bir bloğa konur; müşteri mesajları talimata hiç girmez. Talimat sürümü (`PROMPT_VERSION`) her asistan mesajıyla kaydedilir.
- **Sipariş ve iptal:** asistan sipariş açamaz ve iptal edemez, yalnızca taslak hazırlar. Müşteri karttaki düğmeye basınca `POST /api/b/<slug>/confirm` çalışır ve model devreye girmez: taslağın bu müşteriye ait olduğu denetlenir, fiyat yeniden hesaplanır (değiştiyse sipariş açılmaz), taslak siparişle aynı veritabanı işleminde bir kez kullanılır (`services/chat_orders.py`). İptal yalnızca "Hazırlanıyor" durumunda olur.
- **Önceki sonuçlar:** eski turların araç adımları modele yeniden gönderilmez; son araç sonuçlarının kısa metni etiketli bir veri bloğunda gider.
- **Kayıt:** her model çıktısı, araç isteği ve araç sonucu süre ve token sayısıyla `messages` tablosuna yazılır. Müşteri soru, cevap ve sade adım satırlarını ("Sipariş sorgulandı") görür; araç adı, argüman ve süre işletme panelindedir.
- **Hata:** API erişilemezse sistem "yapay zekâ servisi şu an kullanılamıyor" der, cevap uydurmaz.

## Çok işletmeli veri ayrımı

Ayrım tek bir yere güvenmez; katmanlıdır:

1. **Veritabanı:** işletmeye ait her tabloda `business_id` vardır. Alt tablolar üst tabloya `(id, business_id)` bileşik yabancı anahtarıyla bağlanır; bir sipariş kalemi başka işletmenin siparişine bağlanamaz.
2. **Servis katmanı:** görünümler ve araçlar `Model.query` kullanmaz. Her servis fonksiyonu `business_id` (müşteri verisinde ayrıca `customer_id`) ister; başkasının kaydı için "yok" ile aynı sonucu döndürür, kaydın var olduğu sızmaz.
3. **Kimlik sunucudan gelir:** panel işletmeyi `current_user.business`'tan, sohbet müşteriyi oturumdan alır. Araçlar kimlikleri yalnızca sunucunun verdiği anahtar kelime argümanlarından alır; model argümanına `business_id` koysa bile şemada olmadığı için atılır.
4. **Testler:** izolasyon testleri her katmanı başka işletmenin ya da müşterinin kaydıyla dener. `tests/test_isolation.py` servis fonksiyonlarını yanlış `business_id` ile çağırır. `tests/test_isolation_pages.py` demo verisinde iki işletmenin sahibini birbirinin panel sayfalarına sokar: kimlikli her adres (okuma ve yazma) 404 döner, diğer işletmenin verisi değişmez. Yeni bir kimlikli panel adresi bu teste eklenmezse test düşer.

## Güvenlik

| Konu | Önlem |
|---|---|
| Şifre | `generate_password_hash` (scrypt); düz şifre saklanmaz ve loglanmaz |
| Oturum | `HttpOnly`, `SameSite=Lax` çerez, 8 saatlik oturum |
| CSRF | Flask-WTF; formlarda gizli alan, `fetch` isteklerinde `X-CSRFToken` başlığı |
| Roller | `@role_required`; müşteri paneli göremez, sahip başka işletmeyi yönetemez |
| Clickjacking | Her sayfada `X-Frame-Options: DENY`; yalnızca `/b/<slug>/embed` gömülebilir |
| XSS | Jinja otomatik kaçışlama; sohbet balonları yalnızca `textContent` ile eklenir |
| Kötüye kullanım | Giriş/kayıt/sohbet hız sınırı, müşteri başına günlük mesaj ve işletme başına günlük token limiti |
| Hata ve log | Kullanıcıya sade mesaj; log'da ayrıntı, ama anahtar, şifre ve mesaj içeriği yok |
| Anahtarlar | Yalnızca `.env`; repoda `.env.example` |
| Dış API anahtarları | Veritabanında yalnızca özet; bir kez gösterilir, iptal edilebilir, anahtar başına limit ([api.md](api.md)) |
| Prompt injection | Savunma talimata değil kod sınırlarına dayanır: kimlik sunucudan, şema doğrulama, kapalı araç listesi, veri blokları. 15 saldırı senaryosu ve sınırlar: [security.md](security.md) |

## Gömülebilir sohbet

İşletme sitesine eklenen tek satır `static/js/widget.js` dosyasını yükler. Betik sağ alta bir düğme ekler, düğmeye basılınca `/b/<slug>/embed` sayfası bir iframe içinde açılır. `/login` sayfası iframe içinde açılmadığı için gömülü sayfa kendi giriş formunu taşır. Örnek siteler aynı sunucudan sunulduğu için oturum çerezi iframe içinde de gönderilir. Başka bir alan adına gömmek için `SameSite=None; Secure` çerez ve HTTPS gerekir; bu kapsam dışındadır.

## Test ve sürekli entegrasyon

- `pytest` testleri bellekte SQLite ile çalışır; LLM yerine sahte istemci ya da sahte `run_agent` kullanılır.
- GitHub Actions her PR'da ve `main`'e her push'ta testleri, `flask init-db`, `seed.py --reset` ve `python run.py` + `/health` kontrolünü çalıştırır. `main` korumalıdır ve bu kontrol zorunlu durum kontrolüdür.
