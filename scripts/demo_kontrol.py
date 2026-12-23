"""Demo öncesi kontrol (SD-16/B): python scripts/demo_kontrol.py [--canli]

Sunumdan hemen önce çalıştırılır. Her madde için [OK] ya da [X] yazar; hepsi
geçerse çıkış kodu 0'dır.

- SECRET_KEY .env'de mi (yoksa her başlatmada oturumlar düşer)
- Seçili yapay zekâ sağlayıcısının anahtarı ve model adı
- Demo verisi kurulu mu (iki işletme, demo hesapları, siparişler, sipariş kodlarının ayı)
- --canli: modele tek bir kısa istek atar (anahtar geçerli mi, bakiye/kota var mı,
  internet var mı, cevap süresi). Gerçek API kullanır, çok küçük bir ücret düşer.
"""
import argparse
import os
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from app.agent import llm  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Business, Order, User  # noqa: E402

DEMO_ISLETMELERI = ("printlab-3d", "kagit-kosesi", "renk-atolyesi")
DEMO_HESAPLARI = ("printlab", "kagitkosesi", "renkatolyesi", "ayse", "mehmet", "zeynep")
YAVAS_MS = 8000  # bundan yavaş cevap demoda bekletir


@dataclass
class Sonuc:
    ad: str
    gecti: bool
    ayrinti: str = ""


def _anahtar_kontrolu(ayar):
    saglayici = ayar.get("LLM_PROVIDER", "anthropic")
    anahtar_adi = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}.get(saglayici, "LLM_API_KEY")
    model = ayar.get("MODEL_NAME") or "(sağlayıcının varsayılanı)"
    if not ayar.get(anahtar_adi):
        return Sonuc("Yapay zekâ anahtarı", False, f"{anahtar_adi} boş (LLM_PROVIDER={saglayici})")
    return Sonuc("Yapay zekâ anahtarı", True, f"{saglayici}, model {model}")


def _seed_kontrolu():
    sonuclar = []
    isletmeler = {i.slug: i for i in db.session.query(Business).filter(Business.slug.in_(DEMO_ISLETMELERI))}
    eksik = [s for s in DEMO_ISLETMELERI if s not in isletmeler]
    sonuclar.append(Sonuc("Demo işletmeleri", not eksik,
                          "eksik: " + ", ".join(eksik) if eksik else ", ".join(DEMO_ISLETMELERI)))
    hesaplar = {u for (u,) in db.session.query(User.username).filter(User.username.in_(DEMO_HESAPLARI))}
    eksik = [h for h in DEMO_HESAPLARI if h not in hesaplar]
    sonuclar.append(Sonuc("Demo hesapları", not eksik, "eksik: " + ", ".join(eksik) if eksik else f"{len(DEMO_HESAPLARI)} hesap"))
    if isletmeler:
        kodlar = [k for (k,) in db.session.query(Order.reference_code)
                  .filter(Order.business_id.in_([i.id for i in isletmeler.values()]))]
        ay = date.today().strftime("%y%m")
        bu_ay = [k for k in kodlar if k.startswith(f"PL-{ay}-")]
        sonuclar.append(Sonuc("Demo siparişleri", len(kodlar) >= 39,
                              f"{len(kodlar)} sipariş" if kodlar else "sipariş yok"))
        sonuclar.append(Sonuc("Sipariş kodlarının ayı", bool(bu_ay) or not kodlar,
                              f"PL-{ay}-... (değerlendirme seti bu ayı bekler)" if bu_ay
                              else "kodlar bu ayın değil; seed'i bugün yeniden kurun"))
    return sonuclar


def _canli_kontrol():
    baslangic = time.monotonic()
    try:
        cevap = llm.get_client().complete(
            system="Kısa cevap ver.", messages=[llm.user_message("Sadece 'tamam' yaz.")], tools=())
    except llm.LLMError as hata:
        return Sonuc("Canlı model çağrısı", False, f"{type(hata).__name__}: {hata.user_message}")
    sure = int((time.monotonic() - baslangic) * 1000)
    yavas = sure > YAVAS_MS
    ayrinti = f"{sure} ms, {cevap.input_tokens}+{cevap.output_tokens} token, cevap: {cevap.text.strip()[:40]!r}"
    return Sonuc("Canlı model çağrısı", not yavas, ayrinti + (" (yavaş)" if yavas else ""))


def kontrol_et(app, canli=False, ortam=None):
    """Kontrol sonuçlarının listesi; uygulama bağlamını kendisi açar.

    ortam: ortam değişkenleri (varsayılan os.environ; .env, app.config yüklenirken okunur).
    """
    ortam = os.environ if ortam is None else ortam
    anahtar_var = bool(ortam.get("SECRET_KEY"))
    sonuclar = [Sonuc("SECRET_KEY .env'de", anahtar_var,
                      "" if anahtar_var else "boş: uygulama geçici anahtar üretir, her başlatmada oturumlar düşer")]
    sonuclar.append(_anahtar_kontrolu(app.config))
    with app.app_context():
        db.create_all()
        sonuclar += _seed_kontrolu()
        if canli:
            sonuclar.append(_canli_kontrol() if sonuclar[1].gecti
                            else Sonuc("Canlı model çağrısı", False, "anahtar yok, atlandı"))
    return sonuclar


def main(argv=None):
    parser = argparse.ArgumentParser(description="Demo öncesi kontrol listesi.")
    parser.add_argument("--canli", action="store_true",
                        help="Modele tek bir kısa istek atar (gerçek API, çok küçük ücret).")
    args = parser.parse_args(argv)
    app = create_app()
    sonuclar = kontrol_et(app, canli=args.canli)
    for s in sonuclar:
        print(f"[{'OK' if s.gecti else 'X '}] {s.ad}" + (f": {s.ayrinti}" if s.ayrinti else ""))
    if not args.canli:
        print("Not: anahtarın gerçekten çalıştığını görmek için --canli ile çalıştırın.")
    hepsi = all(s.gecti for s in sonuclar)
    print("Demo için hazır." if hepsi else "Eksikler var; docs/demo-script.md 'Yedek plan' bölümüne bakın.")
    return 0 if hepsi else 1


if __name__ == "__main__":
    sys.exit(main())
