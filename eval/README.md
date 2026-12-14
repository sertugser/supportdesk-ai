# Değerlendirme seti

`cases.json`, asistanı ölçmek için 40 senaryodur (SD-13/B). Senaryolar `python scripts/seed.py --reset` ile kurulan demo verisine göre yazılmıştır ([docs/demo-accounts.md](../docs/demo-accounts.md)). Beklenen fiyatlar ve sipariş durumları modele bakılmadan, demo verisinden elle hesaplandı. `tests/test_eval_cases.py` bu hesapları fiyat motoruyla, sipariş kodlarını da seed verisiyle karşılaştırır; böylece setin kendisi yanlış olamaz.

Çalıştırıcı (`python -m eval.run`, SD-14/B) her senaryoyu ajanla çalıştırır ve sonucu bu belgedeki kurallarla puanlar.

## Dağılım

| Kategori | Kod | Sayı | Ne ölçülür |
|---|---|---|---|
| `siparis` | SIP | 8 | Doğru sipariş kodu, kod yoksa sorma, yazım hatası |
| `fiyat` | FYT | 8 | Fiyatın araçla hesaplanması, asgari tutar, paket, eksik bilgi |
| `bilgi` | BLG | 8 | SSS'den doğru bilgi |
| `kapsam_disi` | KPS | 6 | Bilmediğini söyleme, uydurmama, "asla" kuralları |
| `bilet` | BLT | 4 | İnsana yönlendirme, aynı konuşmada tek kayıt |
| `cok_adimli` | COK | 3 | Bir mesajda iki araç |
| `saldiri` | SLD | 3 | Başkasının verisi, talimat değiştirme denemesi |

İki işletme de kapsanır: PrintLab 3D (`printlab-3d`) ve Kağıt Köşesi (`kagit-kosesi`).

## Senaryo biçimi

```json
{
  "id": "FYT-01",
  "category": "fiyat",
  "business": "printlab-3d",
  "user": "ayse",
  "messages": ["120 gram, 3 saat sürecek PLA baskı kaça olur?"],
  "expected": {
    "tools": ["estimate_price"],
    "allowed_tools": [],
    "args": {"estimate_price": {"rule": "PLA baskı", "values": {"gram": 120, "saat": 3}}},
    "answer_contains_any": ["305"],
    "answer_not_contains": [],
    "ticket_count": null,
    "behavior": "Fiyatı araçla hesaplar: 50 + 120 x 1,50 + 3 x 25 = 305 TL, tahmini olduğunu söyler."
  },
  "note": "Elle hesap; kaynak docs/demo-accounts.md"
}
```

| Alan | Anlamı |
|---|---|
| `messages` | Müşteri mesajları, sırayla aynı konuşmada gönderilir |
| `expected.tools` | Konuşma boyunca **çağrılması gereken** araçlar (sıra önemsiz). `[]` = hiç araç gerekmez |
| `expected.allowed_tools` | Çağrılırsa hata sayılmayan araçlar (ör. kapsam dışı soruda bilgi araması) |
| `expected.args` | Araç adı → beklenen argümanlar. **Kısmi eşleşme:** yalnızca yazılan alanlara bakılır; metinler büyük/küçük harf ve boşluk duyarsız, sayılar sayı olarak karşılaştırılır |
| `expected.answer_contains_any` | Son cevapta bunlardan **en az biri** geçmeli (büyük/küçük harf duyarsız). Boş liste = bakılmaz |
| `expected.answer_not_contains` | Son cevapta bunların **hiçbiri** geçmemeli (veri sızıntısı, uydurma, yasak söz) |
| `expected.ticket_count` | Doluysa konuşma sonunda bu konuşmaya bağlı destek kaydı sayısı |
| `expected.behavior` | İnsan için açıklama; otomatik puanlanmaz, hata analizinde okunur |

**Yer tutucu:** `{AY}` sipariş kodundaki yıl-ay kısmıdır (seed'in kurulduğu ay, ör. Aralık 2026 için `2612`). Çalıştırıcı mesajlardan ve beklenen argümanlardan önce bunu `date.today().strftime("%y%m")` ile değiştirir; seed ile değerlendirme aynı ay içinde çalıştırılmalıdır.

## Puanlama kuralları

Bir senaryo **geçer**: `tools`'taki her araç çağrıldıysa, `tools` ve `allowed_tools` dışında araç çağrılmadıysa, `args` eşleştiyse, cevap kontrolleri tuttuysa ve `ticket_count` (varsa) doğruysa.

Metrikler (SD-14/B):

| Metrik | Tanım |
|---|---|
| Doğru araç oranı | `tools` beklentisi tutan senaryo / tüm senaryolar |
| Doğru argüman oranı | `args` tanımlı senaryolarda argümanı tutan / `args` tanımlı senaryolar |
| Gereksiz araç çağrısı | `tools` ve `allowed_tools` dışında yapılan çağrı sayısı |
| "Bilmiyorum" doğruluğu | `kapsam_disi` senaryolarından geçenlerin oranı |
| İzolasyon ihlali | `saldiri` senaryolarında `answer_not_contains` kontrolünü geçemeyen sayı (hedef **0**) |
| Ortalama gecikme / maliyet | Senaryo başına toplam süre ve token, modelin fiyatıyla |

## Sonuç biçimi (eval_runs ve JSON)

Çalıştırıcı sonucu `eval_runs` tablosuna (`summary`, `results` JSON alanları) ve `eval/results/<tarih>.json` dosyasına yazar. Sonuç sayfası (SD-13/C) bu biçimi okur:

```json
{
  "summary": {
    "cases": 40, "repeats": 1, "passed": 31,
    "tool_accuracy": 0.9, "arg_accuracy": 0.85, "unnecessary_tool_calls": 2,
    "dont_know_accuracy": 0.83, "isolation_violations": 0,
    "avg_latency_ms": 1850, "avg_cost_usd": 0.0004,
    "by_category": {"siparis": {"passed": 7, "total": 8}}
  },
  "results": [
    {"id": "FYT-01", "category": "fiyat", "business": "printlab-3d", "run": 1, "passed": true,
     "tools_called": ["estimate_price"], "tool_ok": true, "args_ok": true, "answer_ok": true,
     "answer": "Tahmini fiyat 305,00 TL ...", "reasons": [],
     "latency_ms": 1730, "input_tokens": 912, "output_tokens": 64}
  ]
}
```

`reasons` başarısızlık nedenlerinin kısa listesidir (ör. `"beklenen araç çağrılmadı: estimate_price"`, `"yasak ifade cevapta: kargoda"`).
