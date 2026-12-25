# API

Bir işletme, asistanını kendi sitesinin sunucusundan API anahtarıyla kullanabilir. API yalnızca **genel soruları** cevaplar: SSS, ürün ve fiyat. Sipariş sorgulama, sipariş, iptal ve destek kaydı müşteri girişi istediği için yalnızca sohbettedir.

## Anahtar

İşletme panelinde **API anahtarları** sayfasından oluşturulur (işletme başına en fazla 5 etkin anahtar). Anahtar yalnızca bir kez gösterilir; veritabanında özeti durur. Kaybolursa ya da sızarsa iptal edip yenisini oluşturun; iptal hemen geçerlidir ve geri alınamaz.

Anahtar gizlidir. İsteği tarayıcıdan değil sitenizin sunucusundan gönderin; HTML ya da JavaScript koduna konan anahtarı herkes görebilir. API bu yüzden CORS başlığı göndermez.

## `POST /api/v1/ask`

```bash
curl -X POST http://127.0.0.1:5000/api/v1/ask \
  -H "Authorization: Bearer sda_..." \
  -H "Content-Type: application/json" \
  -d '{"message": "Teslim süresi ne kadar?"}'
```

```json
{"ok": true, "data": {"answer": "Standart baskılar 3-5 iş günü içinde hazırlanır.", "tools_used": ["search_knowledge"]}}
```

`answer` düz metindir; sayfanıza koyarken HTML olarak kaçışlayın. Her soru tek başınadır, önceki sorular hatırlanmaz.

Hata biçimi: `{"ok": false, "error": {"code": 401, "message": "..."}}`

| Kod | Anlamı |
|---|---|
| 400 | Gövde JSON değil, `message` boş ya da `MESAJ_UZUNLUK` (1000) karakterden uzun |
| 401 | Anahtar yok, yanlış ya da iptal edilmiş |
| 429 | Hız sınırı, anahtarın günlük istek hakkı ya da işletmenin günlük token kotası doldu |
| 503 | Yapay zekâ servisine ulaşılamadı |

## Sınırlar

| Ayar (`.env`) | Varsayılan | Kapsam |
|---|---|---|
| `API_RATE_LIMIT` | `30 per minute` | Anahtar başına; geçersiz anahtarda IP başına |
| `API_GUNLUK_ISTEK_LIMITI` | 200 | Anahtar başına, Türkiye saatiyle gün. Model hatasıyla biten istek de sayılır |
| `GUNLUK_TOKEN_LIMITI` | 3.000.000 | İşletme başına, sohbetle ortak |

Soru ve cevap metni saklanmaz; yalnızca istek zamanı ve token sayısı tutulur. Bu yüzden API soruları paneldeki "Konuşmalar" ve "Cevaplanamayan sorular" sayfalarında görünmez.

Proje yerelde çalışır. Gerçek sitelere açmadan önce HTTPS gerekir: anahtar her istekte başlıkta gider.
