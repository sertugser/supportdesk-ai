# Demo hesapları ve demo verisi

Demo verisi tek komutla sıfırdan kurulur:

```bash
python scripts/seed.py --reset
```

`--reset` tüm tabloları silip baştan kurar; her prova ve değerlendirme aynı noktadan başlar. `--reset` olmadan, veritabanında kayıt varsa betik hiçbir şey silmeden durur.

Kayıtlarınızı silmeden yalnızca eksik örnek işletmeleri eklemek için:

```bash
python scripts/seed.py --ekle
```

Tüm veriler uydurmadır, gerçek kişi ya da işletme verisi yoktur.

## Hesaplar

Tüm demo hesaplarının şifresi: **`demo12345`**

| Kullanıcı adı | Rol | Not |
|---|---|---|
| `printlab` | İşletme sahibi | PrintLab 3D (`/b/printlab-3d`) |
| `kagitkosesi` | İşletme sahibi | Kağıt Köşesi (`/b/kagit-kosesi`) |
| `renkatolyesi` | İşletme sahibi | Renk Atölyesi (`/b/renk-atolyesi`) |
| `ayse` | Müşteri | Üç işletmede de siparişi var |
| `mehmet` | Müşteri | Üç işletmede de siparişi var |
| `zeynep` | Müşteri | Üç işletmede de siparişi var |
| `elif`, `can`, `deniz`, `burak`, `selin` | Müşteri | Yalnızca Renk Atölyesi'nde siparişleri var |

## İşletmeler

### PrintLab 3D (`printlab-3d`)
3D baskı atölyesi. Ton: samimi.

- **Ürünler:** PLA Filament (650 TL / makara), PETG Filament (800 TL / makara), 3D Model Tasarım (400 TL / saat)
- **Fiyat kuralları:** temel ücret + gram x birim fiyat + saat x saatlik ücret, tam liraya yukarı yuvarlanır

  | Kural | Temel | Gram | Saat | Asgari |
  |---|---|---|---|---|
  | PLA baskı | 50 TL | 1,50 TL | 25 TL | 100 TL |
  | PETG baskı | 50 TL | 2,00 TL | 30 TL | 120 TL |
  | ABS baskı | 50 TL | 2,20 TL | 35 TL | 120 TL |

  Örnek: 120 g, 3 saatlik PLA baskı = 50 + 120 x 1,50 + 3 x 25 = **305 TL**
- **SSS:** teslim süresi, PLA/PETG/ABS farkı, iade ve değişim, dosya formatları, fiyatlandırma, kargo

### Kağıt Köşesi (`kagit-kosesi`)
Kırtasiye ve baskı merkezi. Ton: resmi.

- **Ürünler (sabit fiyat):** Kurşun Kalem (12,50 TL), A4 Defter (45 TL), Fosforlu Kalem Seti (89 TL / set), A4 Fotokopi Kağıdı (185 TL / 500 yaprak), Kartvizit (250 TL / 100 adet)
- **Fiyat kuralları (sayfa başı):** Siyah beyaz baskı 1 TL (asgari 5 TL), Renkli baskı 4 TL (asgari 10 TL)

  Örnek: 200 sayfa renkli baskı = 200 x 4 = **800 TL**
- **SSS:** toplu baskı teslim süresi, spiral cilt, iade koşulları, mağaza ve çalışma saatleri, kargo

### Renk Atölyesi (`renk-atolyesi`)
Kişiye özel baskılı hediye. Ton: samimi. Diğer ikisinden farkı bol verisidir: 13 ürün, 6 fiyat kuralı, 32 bilgi kaydı ve 8 müşteriye ait 30 sipariş. Veri: `scripts/demo_renk_atolyesi.py`

- **Fiyat kuralları:** Kupa baskı 180 TL / adet, Tişört baskı 100 TL + 320 TL / adet, Davetiye 250 TL + 9 TL / adet, Fotoğraf baskı 10x15 6 TL / adet (asgari 60 TL), Rozet 12 TL / adet (asgari 240 TL), Sticker 3 TL / adet (asgari 150 TL)

  Örnek: 3 tişört = 100 + 3 x 320 = **1.060 TL**
- **Bilgi kayıtları:** teslim, kargo, iade, iptal, ödeme, taksit, fatura, fotoğraf kalitesi, dosya türleri, tasarım, yıkama, bedenler, davetiye, kurumsal sipariş, telif, gizlilik, adres
- **Örnek sorular:** [demo-questions.md](demo-questions.md)

## Siparişler

Sipariş kodları uygulamanın kendi kuralıyla üretilir: `PL-<yıl><ay>-<sıra>`, sıra işletme başına 1'den başlar. Aşağıdaki kodlar Aralık 2026'da kurulmuş veriye göredir (`PL-2612-...`); başka bir ayda kurulursa ortadaki dört hane o aya göre değişir. Tahmini teslim tarihleri kurulum gününe göre hesaplanır.

| İşletme | Kod | Müşteri | Durum | Tahmini teslim |
|---|---|---|---|---|
| PrintLab 3D | `PL-2612-0001` | ayse | Basılıyor | 3 gün sonra |
| PrintLab 3D | `PL-2612-0002` | mehmet | Kargoda | yarın |
| PrintLab 3D | `PL-2612-0003` | ayse | Teslim edildi | 5 gün önce |
| PrintLab 3D | `PL-2612-0004` | zeynep | Hazırlanıyor | 5 gün sonra |
| PrintLab 3D | `PL-2612-0005` | mehmet | İptal | yok |
| Kağıt Köşesi | `PL-2612-0001` | zeynep | Hazırlanıyor | 2 gün sonra |
| Kağıt Köşesi | `PL-2612-0002` | ayse | Basılıyor | yarın |
| Kağıt Köşesi | `PL-2612-0003` | mehmet | Teslim edildi | 3 gün önce |
| Kağıt Köşesi | `PL-2612-0004` | ayse | Kargoda | yarın |
| Renk Atölyesi | `PL-2612-0001` | ayse | Kargoda | yarın |
| Renk Atölyesi | `PL-2612-0002` | mehmet | Basılıyor | 3 gün sonra |
| Renk Atölyesi | `PL-2612-0003` | zeynep | Hazırlanıyor | 6 gün sonra |

Renk Atölyesi'nin kalan 27 siparişi panelde, Siparişler sayfasında görünür.

## Demoda işletme ayrımını göstermek

Aynı kod iki işletmede farklı müşterilere aittir. Örneğin `ayse` olarak:

- Kağıt Köşesi sohbetinde "PL-2612-0002 nerede?" → kendi siparişi, **Basılıyor**.
- PrintLab 3D sohbetinde aynı soru → **bulunamadı** (o kod orada `mehmet`'in siparişi).
