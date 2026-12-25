# Veri modeli (SD-01/D)

SupportDesk AI çok işletmeli (multi-tenant) bir sistemdir: tek veritabanında birden fazla işletmenin verisi durur. Bu belge tabloları, alanları ve veri ayrımını sağlayan kuralları anlatır. Kod karşılığı `app/models/` altındadır (SD-01/E).

## Temel kurallar

1. **İşletmeye ait her tabloda `business_id` vardır** ve her sorgu bu alanla filtrelenir. Görünümler ve ajan araçları veriye doğrudan `Model.query` ile değil, servis katmanı (`app/services/`, SD-04/A) üzerinden ulaşır.
2. **Alt tablolarda da `business_id` tutulur** (ör. `order_items`, `messages`). Böylece her tablo tek başına filtrelenebilir. Tutarlılık için alt tablo, üst tabloya `(üst_id, business_id)` bileşik yabancı anahtarıyla bağlanır: bir sipariş kalemi başka işletmenin siparişine veritabanı seviyesinde bile bağlanamaz.
3. **Müşteriye ait verilerde `customer_id` de vardır** (`orders`, `conversations`, `tickets`, `feedback`). Müşteri yalnızca kendi kaydını görür.
4. **Para tutarları kuruş cinsinden tam sayıdır** (`*_kurus`, ör. 12,50 TL = `1250`). Kayan nokta yuvarlama hatası olmasın ve SQLite'ın `Decimal` desteği olmadığı için.
5. **Kod değerleri İngilizce, arayüz metinleri Türkçedir.** Ör. sipariş durumu veritabanında `shipped`, ekranda "Kargoda".
6. Her tabloda `created_at`; değişebilen kayıtlarda `updated_at` vardır (UTC).
7. SQLite'ta yabancı anahtar kontrolü her bağlantıda `PRAGMA foreign_keys=ON` ile açılır.

## `business_id` istisnaları

| Tablo | Neden `business_id` yok |
|---|---|
| `users` | Kimlik tüm sistem için ortaktır. Bir müşteri birden fazla işletmenin sohbetini kullanabilir. İşletme sahibi işletmesine `businesses.owner_id` ile bağlanır. |
| `businesses` | Tenant'ın kendisidir; diğer tablolardaki `business_id` bu tablonun `id`'sidir. |
| `eval_runs` | Değerlendirme, ajanın tamamını iki işletmenin senaryolarıyla birlikte ölçer; tek bir işletmenin verisi değildir. Senaryo bazlı sonuçlarda işletme slug'ı JSON içinde tutulur. |

## ER diyagramı

```mermaid
erDiagram
    users ||--o| businesses : "sahibi (owner_id)"
    businesses ||--o{ products : ""
    businesses ||--o{ pricing_rules : ""
    businesses ||--o{ knowledge_entries : ""
    businesses ||--o{ orders : ""
    users ||--o{ orders : "müşteri"
    orders ||--|{ order_items : ""
    products |o--o{ order_items : ""
    orders ||--o{ order_status_history : ""
    businesses ||--o{ conversations : ""
    users ||--o{ conversations : "müşteri"
    conversations ||--o{ messages : ""
    conversations |o--o| tickets : ""
    users ||--o{ tickets : "müşteri"
    tickets ||--o{ ticket_replies : ""
    messages ||--o| feedback : ""
    businesses ||--o{ api_keys : ""
    api_keys ||--o{ api_requests : ""

    users {
        int id PK
        string username UK
        string email "isteğe bağlı"
        string password_hash
        string role "owner | customer"
        datetime created_at
    }
    businesses {
        int id PK
        int owner_id FK,UK
        string name
        string slug UK
        text description
        string tone "formal | friendly"
        string working_hours
        text never_rules
        text routing_rules
        text enabled_tools "JSON liste"
        datetime created_at
        datetime updated_at
    }
    products {
        int id PK
        int business_id FK
        string name
        text description
        int unit_price_kurus
        string unit_label
        bool is_active
        datetime created_at
        datetime updated_at
    }
    pricing_rules {
        int id PK
        int business_id FK
        string name
        string rule_type "fixed | per_unit | linear"
        int base_kurus
        text parameters "JSON"
        string unit_label
        int min_kurus
        int rounding_kurus
        bool is_active
        datetime created_at
        datetime updated_at
    }
    knowledge_entries {
        int id PK
        int business_id FK
        string title
        text content
        datetime created_at
        datetime updated_at
    }
    orders {
        int id PK
        int business_id FK
        int customer_id FK
        string reference_code
        string status
        int total_kurus
        date estimated_delivery
        datetime created_at
        datetime updated_at
    }
    order_items {
        int id PK
        int business_id FK
        int order_id FK
        int product_id FK "boş olabilir"
        string description
        int quantity
        int unit_price_kurus
        int line_total_kurus
        datetime created_at
    }
    order_status_history {
        int id PK
        int business_id FK
        int order_id FK
        string status
        string note
        datetime created_at
    }
    conversations {
        int id PK
        int business_id FK
        int customer_id FK
        string title
        datetime created_at
        datetime updated_at
    }
    messages {
        int id PK
        int business_id FK
        int conversation_id FK
        string role "user | assistant | tool"
        text content
        string tool_name
        text tool_args "JSON"
        text tool_result "JSON"
        int duration_ms
        int input_tokens
        int output_tokens
        string prompt_version
        datetime created_at
    }
    tickets {
        int id PK
        int business_id FK
        int customer_id FK
        int conversation_id FK,UK
        string reference_code
        string subject
        text summary
        string priority "low | normal | high"
        string status "open | in_progress | closed"
        text owner_note
        datetime created_at
        datetime updated_at
    }
    ticket_replies {
        int id PK
        int business_id FK
        int ticket_id FK
        text content
        datetime created_at
    }
    feedback {
        int id PK
        int business_id FK
        int message_id FK,UK
        int customer_id FK
        int rating "+1 | -1"
        datetime created_at
        datetime updated_at
    }
    api_keys {
        int id PK
        int business_id FK
        string name
        string prefix
        string key_hash UK
        datetime revoked_at "boşsa etkin"
        datetime created_at
    }
    api_requests {
        int id PK
        int business_id FK
        int api_key_id FK
        int input_tokens
        int output_tokens
        datetime created_at
    }
    eval_runs {
        int id PK
        string model_name
        string prompt_version
        int case_count
        int repeats
        text summary "JSON metrikler"
        text results "JSON senaryo sonuçları"
        datetime started_at
        datetime finished_at
        datetime created_at
    }
```

## Tablolar

### `users`
| Alan | Tür | Not |
|---|---|---|
| `username` | metin(40), benzersiz | Giriş adı |
| `email` | metin(254), boş olabilir | `IZIN_VERILEN_ALAN_ADI` doluysa kayıtta zorunlu |
| `password_hash` | metin(255) | `generate_password_hash`; düz şifre hiçbir yerde tutulmaz |
| `role` | `owner` / `customer` | Rol kontrolü SD-02/B |

### `businesses`
| Alan | Tür | Not |
|---|---|---|
| `owner_id` | FK `users`, **benzersiz** | Bir işletme sahibi = bir işletme |
| `slug` | metin(50), **benzersiz** | Yalnızca küçük harf, rakam, tire; `admin`, `api` gibi sözcükler yasak (SD-02/D). `/b/<slug>` adresi |
| `tone` | `formal` / `friendly` | Ajan ayarı (SD-11/A) |
| `working_hours`, `never_rules`, `routing_rules` | metin | Talimat oluşturucuya veri bloğu olarak girer (SD-05/B) |
| `enabled_tools` | JSON liste | Kapalı araçlar modele gösterilmez (SD-05/C) |

### `products`
Ürün ve hizmetler (SD-09/A). Silinmez, `is_active=False` ile pasife alınır; böylece eski sipariş kalemleri bozulmaz. Fiyat negatif olamaz (`CHECK`).

### `pricing_rules`
Fiyat kuralı motoru (SD-07/A) bu kayıtları okur; `eval` kullanılmaz.

| `rule_type` | Hesap | Kullanılan alanlar |
|---|---|---|
| `fixed` | `base_kurus` | `base_kurus` |
| `per_unit` | `miktar x katsayı` | `parameters` içinde tek parametre |
| `linear` | `base_kurus + Σ(parametre x katsayı)` | `base_kurus`, `parameters` |

`parameters` örneği (PrintLab 3D, PLA baskı):
```json
[
  {"name": "gram", "unit": "g", "coefficient_kurus": 150},
  {"name": "saat", "unit": "saat", "coefficient_kurus": 2500}
]
```
Sonuç `min_kurus`'tan küçükse asgari tutar uygulanır; `rounding_kurus` doluysa sonuç bu adıma yukarı yuvarlanır (ör. `100` = tam liraya). Kural adı işletme içinde benzersizdir.

### `knowledge_entries`
SSS ve işletme bilgileri; `search_knowledge` aracı yalnızca ilgili işletmenin kayıtlarında arar (SD-07/B).

### `orders`, `order_items`, `order_status_history`
- `reference_code`: müşterinin sohbette yazacağı kod (ör. `PL-2412-0007`). **İşletme başına benzersiz**: `UNIQUE(business_id, reference_code)`.
- `status`: `preparing` (Hazırlanıyor), `printing` (Basılıyor), `shipped` (Kargoda), `delivered` (Teslim edildi), `cancelled` (İptal).
- `order_items.product_id` boş olabilir (katalogda olmayan özel iş). Kalem fiyatı sipariş anındaki değerdir; ürün fiyatı değişse de eski sipariş değişmez.
- `order_status_history`: her durum değişikliği bir satır (SD-09/B "geçmişi tutulur"). Issue'daki listede olmayan tek ek tablodur.

### `conversations`, `messages`
- Konuşma bir müşteri ve bir işletmeye aittir.
- `messages` ajan döngüsünün her adımını tutar: müşteri mesajı (`user`), model çıktısı ve araç isteği (`assistant`, `tool_name` + `tool_args`), araç sonucu (`tool`, `tool_result`). `duration_ms`, `input_tokens`, `output_tokens` maliyet ve gecikme ölçümü içindir; `prompt_version` talimat sürümünü değerlendirmeyle eşler (SD-05/B).
- Sipariş ve iptal taslağı ayrı tablo değildir: `prepare_order` / `cancel_order` aracının `tool_result` alanıdır (`status`: `awaiting_confirmation`, onaydan sonra `confirmed`). Müşterinin onayı da üç satırlık bir tur olarak yazılır (`tool_name`: `confirm_order` ya da `confirm_cancel`).
- Günlük mesaj ve token sınırları (SD-12/B) bu tablodan `(business_id, created_at)` indeksiyle sayılır.

### `tickets`
- Ajanın `create_ticket` aracıyla açılır (SD-06/B).
- `conversation_id` **benzersiz**: aynı konuşmada ikinci kayıt açılmaz, mevcut kayıt güncellenir. (SQLite'ta birden fazla `NULL` serbesttir, konuşmasız kayıtlar etkilenmez.)
- `reference_code` işletme başına benzersizdir (ör. `DK-0003`).

### `ticket_replies`
İşletme sahibinin kayda yazdığı, müşterinin `/me/tickets` sayfasında gördüğü yanıtlar. Yapay zekânın hazırladığı taslak bu tabloya yazılmaz; yalnızca sahibin gönderdiği metin yazılır. Eski bir veritabanında tablo `flask init-db` ile eklenir, var olan veriye dokunulmaz.

### `feedback`
Her ajan cevabına olumlu (`1`) ya da olumsuz (`-1`) oy. `message_id` benzersiz: tekrar oy verilirse kayıt güncellenir (SD-11/C).

### `api_keys`, `api_requests`
- `key_hash` anahtarın SHA-256 özetidir; düz anahtar saklanmaz. `prefix` panelde tanımak için ilk 12 karakterdir. İptal edilen anahtar silinmez, `revoked_at` dolar.
- `api_requests` günlük istek ve token sayacıdır; soru ve cevap metni tutulmaz.
- Eski bir veritabanına `python run.py` ya da `flask init-db` ile eklenir, var olan veriye dokunulmaz.

### `eval_runs`
Değerlendirme çalıştırıcısının (SD-14/B) sonuçları: model adı, talimat sürümü, tekrar sayısı, özet metrikler ve senaryo bazlı sonuçlar (JSON).

## İndeksler ve benzersizlik kuralları

| Tablo | Kural |
|---|---|
| `users` | `UNIQUE(username)` |
| `businesses` | `UNIQUE(slug)`, `UNIQUE(owner_id)` |
| `products` | `INDEX(business_id)` |
| `pricing_rules` | `UNIQUE(business_id, name)` |
| `knowledge_entries` | `INDEX(business_id)` |
| `orders` | `UNIQUE(business_id, reference_code)`, `INDEX(business_id, customer_id)`, `UNIQUE(id, business_id)` (bileşik FK hedefi) |
| `order_items` | FK `(order_id, business_id)` → `orders(id, business_id)` |
| `order_status_history` | FK `(order_id, business_id)` → `orders(id, business_id)` |
| `conversations` | `INDEX(business_id, customer_id)`, `UNIQUE(id, business_id)` |
| `messages` | FK `(conversation_id, business_id)` → `conversations(id, business_id)`, `INDEX(business_id, created_at)`, `UNIQUE(id, business_id)` |
| `tickets` | `UNIQUE(business_id, reference_code)`, `UNIQUE(conversation_id)`, FK `(conversation_id, business_id)` → `conversations(id, business_id)` |
| `api_keys` | `UNIQUE(key_hash)`, `INDEX(business_id)`, `UNIQUE(id, business_id)` |
| `api_requests` | FK `(api_key_id, business_id)` → `api_keys(id, business_id)`, `INDEX(api_key_id, created_at)`, `INDEX(business_id, created_at)` |
| `feedback` | `UNIQUE(message_id)`, FK `(message_id, business_id)` → `messages(id, business_id)` |

Ek `CHECK` kuralları: tutarlar ve miktarlar negatif olamaz; `role`, `status`, `rule_type`, `priority` yalnızca listelenen değerleri alır; `rating` yalnızca `1` veya `-1`.
