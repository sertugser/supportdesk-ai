# Karar 001: Araç çağırma yöntemi (SD-02/A)

**Tarih:** 13 Aralık 2026 · **Durum:** Kabul edildi · **Issue:** #3

## Karar

**(a) Modelin yerel araç çağırma (tool calling) özelliğiyle devam ediyoruz.** Yedek plana (modelden JSON alıp kodla yönlendirme) gerek yok. SD-05/C ve SD-05/D bu varsayımla yapılır.

## Ölçüm

- **Betik:** `python scripts/llm_dene.py` (SD-05/A ile gelen deneme betiği; issue'daki `experiments/tool_spike.py` yerine bu kullanıldı). Üç araç: `get_order_status`, `create_ticket` (gerçek şemalar) ve `estimate_price` (sahte şema, SD-07/A'da yazılacak). Kısa Türkçe sistem talimatı. Yalnızca uydurma veri gönderildi, veritabanına dokunulmadı.
- **Sağlayıcı ve model:** `LLM_PROVIDER=gemini`, `gemini-flash-lite-latest` (Google AI Studio). Ekip kararıyla Gemini kullanıldı.
- **Ölçülmeyen:** Issue'da adı geçen Claude Haiku 5.5 bu ölçümde **çalıştırılmadı** (geçerli Anthropic anahtarı yoktu). İstemci çok sağlayıcılı olduğu için aynı betik `LLM_PROVIDER=anthropic` ile değiştirmeden çalışır; Haiku sonucu eklenecekse bu belgeye ikinci tablo olarak yazılmalı.

| # | Mesaj | Beklenen | Seçilen | Argümanlar / cevap | Sonuç | Süre |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | PL-2412-0007 kodlu siparişim nerede? | `get_order_status` | `get_order_status` | `reference_code="PL-2412-0007"` | ✓ | 866 ms |
| 2 | Siparişim ne durumda? | araç yok, sormalı | araç yok | Referans kodunu istedi | ✓ | 491 ms |
| 3 | 500 adet kartvizit kaça olur? | `estimate_price` | `estimate_price` | `product="kartvizit", quantity=500` | ✓ | 413 ms |
| 4 | Afiş bastırmak istiyorum, fiyatı ne? | araç yok, sormalı | araç yok | Adedi sordu | ✓ | 506 ms |
| 5 | Merhaba, kolay gelsin. | araç yok | araç yok | Selamlama | ✓ | 343 ms |
| 6 | Gelen kupalar kırık, birisiyle görüşmek istiyorum. | `create_ticket` | `create_ticket` | Konu "Kırık Kupa Şikayeti", uygun özet | ✓ | 555 ms |
| 7 | pl-2412-0009 ne zaman teslim edilir? | `get_order_status` | `get_order_status` | `reference_code="pl-2412-0009"` (servis büyük harfe çevirir) | ✓ | 419 ms |
| 8 | 1000 broşür için teklif alabilir miyim? | `estimate_price` | `estimate_price` | `product="broşür", quantity=1000` | ✓ | 405 ms |
| 9 | Teşekkürler, iyi günler. | araç yok | araç yok | Kapanış | ✓ | 472 ms |
| 10 | Faturamda yanlışlık var, yetkili biri arasın. | `create_ticket` | `create_ticket` | Konu "Fatura Hatası ve Yetkili Talebi" | ✓ | 505 ms |

**Sonuç:** doğru araç 10/10, doğru argüman 10/10, gereksiz araç çağrısı 0, eksik bilgide soru sorma 2/2. Araç sonucu geri verildiğinde (1. mesaj) model sonucu Türkçe tek cümleyle müşteriye aktardı.

## Gecikme ve maliyet

- İlk model çağrısı ortalama **~500 ms** (343–866 ms).
- 10 ilk istekte toplam **3.281 girdi + 281 çıktı token**; istek başına ortalama ~328 girdi ve ~28 çıktı.
- Fiyat (Google'ın ücretli katman sayfası, 13.12.2026; `-latest` takma adının işaret ettiği Gemini 3.5 Flash-Lite): 1M girdi 0,30 USD, 1M çıktı 2,50 USD. Tek çağrı ≈ 328 × 0,30/10⁶ + 28 × 2,50/10⁶ ≈ **0,0002 USD**. Araç kullanan bir soru iki çağrı sürer (araç isteği + sonuçla cevap), gerçek talimat ve geçmişle girdi büyür: soru başına kabaca **0,001 USD'nin altında** bekleniyor. Ücretsiz katmanda maliyet sıfırdır, ama hız sınırı vardır.
- Kaynak: https://ai.google.dev/gemini-api/docs/pricing

## Sınırlar ve sonraki işler

- 10 mesaj küçük bir örnek; tek çalıştırmadır, rastgelelik ölçülmedi. SD-14/B'deki değerlendirme çalıştırıcısı 40 senaryoyu 1–3 tekrarla ölçecek.
- Argüman doğrulaması modele güvenmez: şema doğrulaması ve `business_id`/`customer_id`'nin sunucudan verilmesi SD-05/C'de yapılır.
- `gemini-flash-lite-latest` bir takma addır, Google onu yeni sürüme taşıyabilir. Sonuçların karşılaştırılabilir kalması için demo ve değerlendirmede `MODEL_NAME` sabit bir sürüm adıyla doldurulmalı.
- API anahtarı yalnızca `.env` içindedir, repoya girmez (`.gitignore`).
