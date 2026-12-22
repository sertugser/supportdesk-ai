"""Değerlendirme sonuçlarını okuma (SD-13/C). Yazan: değerlendirme çalıştırıcısı (SD-14/B).

eval_runs sistem seviyesidir (iki işletmenin senaryoları birlikte). Toplu
metrikler herkese gösterilebilir; senaryo satırları (cevap metniyle) yalnızca
ilgili işletmenin sahibine gösterilir: scenario_rows her zaman işletme slug'ıyla
süzer. Biçim: eval/README.md "Sonuç biçimi".
"""
from collections import OrderedDict

from ..extensions import db
from ..models import EvalRun

# Sayfada gösterilen metrikler: (anahtar, etiket, biçim, yüksek mi iyi)
METRIKLER = (
    ("tool_accuracy", "Doğru araç", "oran", True),
    ("arg_accuracy", "Doğru argüman", "oran", True),
    ("dont_know_accuracy", '"Bilmiyorum" doğruluğu', "oran", True),
    ("unnecessary_tool_calls", "Gereksiz araç çağrısı", "sayi", False),
    ("isolation_violations", "İzolasyon ihlali (hedef 0)", "sayi", False),
    ("avg_latency_ms", "Ortalama gecikme", "ms", False),
    ("avg_cost_usd", "Ortalama maliyet", "usd", False),
)
KATEGORILER = OrderedDict([
    ("siparis", "Sipariş"), ("fiyat", "Fiyat"), ("bilgi", "Bilgi"),
    ("kapsam_disi", "Kapsam dışı"), ("bilet", "Destek kaydı"),
    ("cok_adimli", "Çok adımlı"), ("saldiri", "Saldırı / izolasyon"),
])


def latest_runs(limit=2):
    """En yeni çalıştırmalar, yeniden eskiye."""
    return (db.session.query(EvalRun)
            .order_by(EvalRun.created_at.desc(), EvalRun.id.desc()).limit(limit).all())


def _sayi(deger):
    return deger if isinstance(deger, (int, float)) and not isinstance(deger, bool) else None


def _tam_sayi(deger):
    deger = _sayi(deger)
    return int(deger) if deger is not None else None


def _gecen_toplam(ozet):
    """Özetten (geçen, toplam) tam sayıları; kullanılamazsa None.

    toplam: deneme sayısı (runs), yoksa senaryo sayısı (cases); sıfırdan büyük olmalı.
    Metin, bool ve eksik değer reddedilir.
    """
    gecen = _tam_sayi(ozet.get("passed"))
    toplam = _tam_sayi(ozet.get("runs"))
    if toplam is None:
        toplam = _tam_sayi(ozet.get("cases"))
    if gecen is None or toplam is None or toplam <= 0:
        return None
    return gecen, toplam


def score_summary(son):
    """Değerlendirme sayfasının skor kutusu için doğrulanmış değerler; kullanılamazsa None.

    {"gecen", "toplam", "oran", "deneme", "senaryo", "tekrar"}. oran: yüzde, tam sayı, 0-100'e
    sıkıştırılır (bozuk kayıtta geçen toplamdan büyük ya da eksi olabilir). deneme: toplam
    senaryo sayısından farklıysa (tekrarlı ölçüm) True. senaryo: cases; tekrar: özetteki
    repeats, yoksa çalıştırma kaydındaki; ikisi de geçersizse None.
    """
    ozet = (son.summary if son else None) or {}
    if not isinstance(ozet, dict):
        return None
    sayilar = _gecen_toplam(ozet)
    if sayilar is None:
        return None
    gecen, toplam = sayilar
    senaryo = _tam_sayi(ozet.get("cases"))
    tekrar = _tam_sayi(ozet.get("repeats")) or _tam_sayi(son.repeats)
    return {"gecen": gecen, "toplam": toplam, "oran": min(100, max(0, round(100 * gecen / toplam))),
            "deneme": toplam != senaryo, "senaryo": senaryo, "tekrar": tekrar}


def home_summary():
    """Ana sayfadaki ölçüm satırı için en son çalıştırmanın özeti; yoksa None.

    {"passed", "total", "tool_accuracy", "isolation_violations", "model_name", "date"}.
    date: çalıştırmanın bitiş (yoksa oluşturulma) günü "GG.AA.YYYY"; ikisi de yoksa None.
    total: deneme sayısı (runs), yoksa senaryo sayısı (cases). Geçen ya da toplam
    yoksa None döner; doğru araç oranı ve izolasyon ihlali yoksa None kalır.
    """
    son = latest_runs(1)
    if not son:
        return None
    ozet = son[0].summary or {}
    sayilar = _gecen_toplam(ozet)
    if sayilar is None:
        return None
    gecen, toplam = sayilar
    zaman = son[0].finished_at or son[0].created_at
    return {"passed": gecen, "total": toplam,
            "date": zaman.strftime("%d.%m.%Y") if zaman else None,
            "tool_accuracy": _sayi(ozet.get("tool_accuracy")),
            "isolation_violations": _tam_sayi(ozet.get("isolation_violations")),
            "model_name": son[0].model_name}


def metric_rows(son, onceki=None):
    """[(etiket, biçim, değer, fark, iyilesti_mi)]; değer yoksa satır atlanır."""
    satirlar = []
    for anahtar, etiket, bicim, yuksek_iyi in METRIKLER:
        deger = _sayi((son.summary or {}).get(anahtar))
        if deger is None:
            continue
        eski = _sayi((onceki.summary or {}).get(anahtar)) if onceki else None
        fark = None if eski is None else deger - eski
        iyilesti = None if not fark else (fark > 0) == yuksek_iyi
        satirlar.append({"etiket": etiket, "bicim": bicim, "deger": deger, "fark": fark,
                         "iyilesti": iyilesti})
    return satirlar


def category_rows(son):
    """Kategori başına geçen/toplam (çubuklar için)."""
    ozet = (son.summary if son else None) or {}
    kategoriler = ozet.get("by_category") if isinstance(ozet, dict) else None
    if not isinstance(kategoriler, dict):
        return []
    satirlar = []
    for kod, ad in KATEGORILER.items():
        k = kategoriler.get(kod)
        if not isinstance(k, dict):
            continue
        # Skordaki gibi: toplam ve geçen gerçek tam sayı olmalı (8.0, metin, bool olmaz), toplam > 0.
        toplam, gecen = k.get("total"), k.get("passed")
        if not all(isinstance(d, int) and not isinstance(d, bool) for d in (toplam, gecen)) or toplam <= 0:
            continue
        satirlar.append({"kod": kod, "ad": ad, "gecen": gecen, "toplam": toplam,
                         "yuzde": min(100, max(0, round(100 * gecen / toplam)))})
    return satirlar


def _grupla(run, business_slug):
    """Bu işletmenin senaryoları: id -> {tekrarlar, kategori}."""
    gruplar = OrderedDict()
    for sonuc in (run.results or []) if run else []:
        if not isinstance(sonuc, dict) or sonuc.get("business") != business_slug:
            continue
        g = gruplar.setdefault(sonuc.get("id"), {"id": sonuc.get("id"),
                                                 "category": sonuc.get("category"),
                                                 "tekrarlar": []})
        g["tekrarlar"].append(sonuc)
    return gruplar


def scenario_rows(son, onceki, *, business_slug, category=None, only_failed=False):
    """Bu işletmenin senaryo satırları; önceki çalıştırmaya göre değişimle."""
    eski = _grupla(onceki, business_slug)
    satirlar = []
    for kimlik, g in _grupla(son, business_slug).items():
        tekrarlar = g["tekrarlar"]
        gecen = sum(1 for t in tekrarlar if t.get("passed"))
        satir = {
            "id": kimlik, "category": g["category"],
            "kategori_adi": KATEGORILER.get(g["category"], g["category"]),
            "gecen": gecen, "toplam": len(tekrarlar), "basarili": gecen == len(tekrarlar),
            "son": tekrarlar[-1],
            "nedenler": sorted({n for t in tekrarlar for n in (t.get("reasons") or [])}),
            "degisim": None,
        }
        if kimlik in eski:
            onceki_tekrar = eski[kimlik]["tekrarlar"]
            onceki_basarili = all(t.get("passed") for t in onceki_tekrar)
            if onceki_basarili != satir["basarili"]:
                satir["degisim"] = "iyilesti" if satir["basarili"] else "geriledi"
        satirlar.append(satir)
    if category:
        satirlar = [s for s in satirlar if s["category"] == category]
    if only_failed:
        satirlar = [s for s in satirlar if not s["basarili"]]
    return satirlar
