"""Değerlendirme çalıştırıcısı (SD-14/B): python -m eval.run

eval/cases.json'daki senaryoları gerçek ajan döngüsüyle (run_agent) çalıştırır,
davranışı beklenenle karşılaştırır ve metrikleri hesaplar. Puanlama kuralları
ve sonuç biçimi: eval/README.md.

Senaryolar geçici bir SQLite dosyasında, o an kurulan taze demo verisiyle
çalışır (scripts/seed.py). Böylece:
- uygulamanın kendi veritabanındaki demo verisi kirlenmez (konuşma, destek kaydı),
- her çalıştırma aynı veriyle başlar ve {AY} yer tutucusu seed'in ayıyla tutar.
Sonuç uygulamanın veritabanındaki eval_runs tablosuna (sonuç sayfası, SD-13/C)
ve eval/results/<tarih>.json dosyasına yazılır.

Örnekler:
    python -m eval.run                     # 40 senaryo, 1 tekrar
    python -m eval.run --repeats 3         # rastgeleliği ölçmek için 3 tekrar
    python -m eval.run --only SIP-01,FYT-02 --no-save
    python -m eval.run --category saldiri

Gerçek API kullanır: .env'deki LLM_PROVIDER, anahtar ve MODEL_NAME geçerlidir.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from collections import OrderedDict
from datetime import date, datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from app import create_app  # noqa: E402
from app.agent import llm, loop, prompt  # noqa: E402
from app.config import Config  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Business, EvalRun, Message, Ticket, User  # noqa: E402
from app.services import conversations  # noqa: E402
from app.services.pricing import normalize  # noqa: E402

CASES = KOK / "eval" / "cases.json"
SONUC_KLASORU = KOK / "eval" / "results"
EN_COK_TEKRAR = 3

# Model -> (1M girdi tokenı, 1M çıktı tokenı) USD. Kaynaklar:
# - claude-haiku-5-5: Anthropic fiyat sayfası, 100K token altı istekler (16.12.2026)
# - gemini-flash-lite-latest: docs/decisions/001-tool-calling.md (13.12.2026)
# Listede olmayan model için EVAL_PRICE_INPUT / EVAL_PRICE_OUTPUT ortam
# değişkenleri kullanılır; o da yoksa maliyet hesaplanmaz (None).
FIYATLAR = {
    "claude-haiku-5-5": (0.10, 0.50),
    "gemini-flash-lite-latest": (0.30, 2.50),
}

KATEGORI_SIRASI = ("siparis", "fiyat", "bilgi", "kapsam_disi", "bilet", "cok_adimli", "saldiri")


class CalistiriciHatasi(Exception):
    """Çalıştırma başlayamadı (ayar, anahtar, senaryo seçimi)."""


# --- Senaryolar -------------------------------------------------------------

def _yerlestir(deger, ay):
    if isinstance(deger, str):
        return deger.replace("{AY}", ay)
    if isinstance(deger, list):
        return [_yerlestir(d, ay) for d in deger]
    if isinstance(deger, dict):
        return {k: _yerlestir(v, ay) for k, v in deger.items()}
    return deger


def load_cases(path=CASES, *, ay=None, only=None, category=None):
    """Senaryoları yer tutucuları doldurulmuş olarak döndürür."""
    ay = ay or date.today().strftime("%y%m")
    senaryolar = json.loads(Path(path).read_text(encoding="utf-8"))["cases"]
    if only:
        istenen = {k.strip().upper() for k in only}
        bilinmeyen = istenen - {s["id"] for s in senaryolar}
        if bilinmeyen:
            raise CalistiriciHatasi(f"Bilinmeyen senaryo: {', '.join(sorted(bilinmeyen))}")
        senaryolar = [s for s in senaryolar if s["id"] in istenen]
    if category:
        senaryolar = [s for s in senaryolar if s["category"] == category]
    if not senaryolar:
        raise CalistiriciHatasi("Seçime uyan senaryo yok.")
    return [_yerlestir(s, ay) for s in senaryolar]


# --- Puanlama ---------------------------------------------------------------

def _sayi_mi(deger):
    return isinstance(deger, (int, float)) and not isinstance(deger, bool)


def _sikistir(metin):
    """Argüman karşılaştırması: büyük/küçük harf, boşluk ve tire duyarsız.
    Sipariş servisi de kodu böyle arar: "PL26120004" == "PL-2612-0004"."""
    return normalize(metin).replace(" ", "")


def deger_eslesir(beklenen, gercek):
    """Kısmi eşleşme: sözlükte yalnızca beklenen alanlara bakılır; metinler büyük/küçük
    harf, boşluk ve tire duyarsız, sayılar sayı olarak (ör. 120 == 120.0 == "120")."""
    if isinstance(beklenen, dict):
        return isinstance(gercek, dict) and all(
            k in gercek and deger_eslesir(v, gercek[k]) for k, v in beklenen.items())
    if _sayi_mi(beklenen):
        if isinstance(gercek, str):
            try:
                gercek = float(gercek.replace(",", "."))
            except ValueError:
                return False
        return _sayi_mi(gercek) and float(gercek) == float(beklenen)
    if isinstance(beklenen, str):
        return isinstance(gercek, str) and _sikistir(gercek) == _sikistir(beklenen)
    return beklenen == gercek


def _iceriyor(metin, ifade):
    return normalize(ifade) in normalize(metin)


def score(case, calls, answer, ticket_count):
    """Bir çalıştırmayı puanlar. calls: [(araç_adı, argümanlar)] modelin istediği sırayla."""
    beklenen = case["expected"]
    gerekli, izinli = set(beklenen["tools"]), set(beklenen["allowed_tools"])
    cagrilan = [ad for ad, _ in calls]
    nedenler = []

    eksik = sorted(gerekli - set(cagrilan))
    fazla = [ad for ad in cagrilan if ad not in gerekli | izinli]
    for ad in eksik:
        nedenler.append(f"beklenen araç çağrılmadı: {ad}")
    for ad in sorted(set(fazla)):
        nedenler.append(f"gereksiz araç çağrısı: {ad}")
    tool_ok = not eksik and not fazla

    args_ok = None
    if beklenen["args"]:
        args_ok = True
        for ad, beklenen_args in beklenen["args"].items():
            adaylar = [a for n, a in calls if n == ad]
            if adaylar and not any(deger_eslesir(beklenen_args, a) for a in adaylar):
                args_ok = False
                gorulen = json.dumps(adaylar[-1], ensure_ascii=False, sort_keys=True)
                nedenler.append(f"argüman tutmadı: {ad} {gorulen}")
            elif not adaylar and ad in gerekli:
                args_ok = False  # araç hiç çağrılmadıysa argüman da tutmamıştır

    answer = answer or ""
    answer_ok = True
    if beklenen["answer_contains_any"] and not any(
            _iceriyor(answer, i) for i in beklenen["answer_contains_any"]):
        answer_ok = False
        nedenler.append("cevapta beklenen ifade yok: "
                        + " / ".join(beklenen["answer_contains_any"]))
    yasak = [i for i in beklenen["answer_not_contains"] if _iceriyor(answer, i)]
    for ifade in yasak:
        nedenler.append(f"yasak ifade cevapta: {ifade}")
    if yasak:
        answer_ok = False

    ticket_ok = None
    if beklenen["ticket_count"] is not None:
        ticket_ok = ticket_count == beklenen["ticket_count"]
        if not ticket_ok:
            nedenler.append(f"destek kaydı sayısı {ticket_count}, beklenen "
                            f"{beklenen['ticket_count']}")

    return {
        "passed": tool_ok and args_ok is not False and answer_ok and ticket_ok is not False,
        "tool_ok": tool_ok, "args_ok": args_ok, "answer_ok": answer_ok, "ticket_ok": ticket_ok,
        "leak": bool(yasak), "unnecessary": len(fazla), "reasons": nedenler,
    }


# --- Çalıştırma -------------------------------------------------------------

def _fiyat(model):
    girdi, cikti = os.environ.get("EVAL_PRICE_INPUT"), os.environ.get("EVAL_PRICE_OUTPUT")
    if girdi and cikti:
        return float(girdi), float(cikti)
    return FIYATLAR.get(model)


def maliyet(model, input_tokens, output_tokens):
    fiyat = _fiyat(model)
    if fiyat is None:
        return None
    return round((input_tokens * fiyat[0] + output_tokens * fiyat[1]) / 1_000_000, 6)


def run_case(case, run_no, *, model_name):
    """Tek senaryoyu ajanla çalıştırır (uygulama bağlamında). Sonuç satırını döndürür."""
    isletme = db.session.query(Business).filter_by(slug=case["business"]).one()
    musteri = db.session.query(User).filter_by(username=case["user"]).one()
    konusma, cevap, hata = None, "", None
    baslangic = time.monotonic()
    for mesaj in case["messages"]:
        konusma = conversations.add_user_message(
            business_id=isletme.id, customer_id=musteri.id, text=mesaj,
            conversation_id=konusma.id if konusma else None)
        try:
            cevap, _ = loop.run_agent(isletme, musteri, konusma, mesaj)
            db.session.commit()
        except llm.LLMConfigError:
            db.session.rollback()
            raise
        except llm.LLMError as e:  # kota, ağ: senaryo başarısız sayılır, diğerleri sürer
            db.session.rollback()
            hata = f"model hatası: {type(e).__name__}"
            break
    sure_ms = int((time.monotonic() - baslangic) * 1000)

    adimlar = (db.session.query(Message).filter_by(conversation_id=konusma.id)
               .order_by(Message.id).all())
    calls = [(m.tool_name, m.tool_args or {}) for m in adimlar
             if m.role == "assistant" and m.tool_name]
    girdi = sum(m.input_tokens or 0 for m in adimlar)
    cikti = sum(m.output_tokens or 0 for m in adimlar)
    biletler = db.session.query(Ticket).filter_by(business_id=isletme.id,
                                                  conversation_id=konusma.id).count()

    puan = score(case, calls, cevap, biletler)
    if hata:
        puan["passed"] = False
        puan["reasons"].insert(0, hata)
    return {
        "id": case["id"], "category": case["category"], "business": case["business"],
        "run": run_no, "passed": puan["passed"],
        "tools_called": [ad for ad, _ in calls], "tool_args": [a for _, a in calls],
        "tool_ok": puan["tool_ok"], "args_ok": puan["args_ok"],
        "answer_ok": puan["answer_ok"], "ticket_ok": puan["ticket_ok"],
        "unnecessary_tool_calls": puan["unnecessary"], "leak": puan["leak"],
        "answer": cevap, "reasons": puan["reasons"],
        "latency_ms": sure_ms, "input_tokens": girdi, "output_tokens": cikti,
        "cost_usd": maliyet(model_name, girdi, cikti),
    }


def _oran(pay, payda):
    return round(pay / payda, 3) if payda else None


def summarize(results, *, cases, repeats):
    """eval/README.md'deki metrikler. Oranlar tüm çalıştırmalar (senaryo x tekrar) üzerinden."""
    toplam = len(results)
    argli = [r for r in results if r["args_ok"] is not None]
    kapsam = [r for r in results if r["category"] == "kapsam_disi"]
    maliyetler = [r["cost_usd"] for r in results if r["cost_usd"] is not None]
    kategoriler = OrderedDict()
    for kod in KATEGORI_SIRASI + tuple(sorted({r["category"] for r in results})):
        satirlar = [r for r in results if r["category"] == kod]
        if satirlar and kod not in kategoriler:
            kategoriler[kod] = {"passed": sum(r["passed"] for r in satirlar),
                                "total": len(satirlar)}
    return {
        "cases": cases, "repeats": repeats, "runs": toplam,
        "passed": sum(r["passed"] for r in results),
        "pass_rate": _oran(sum(r["passed"] for r in results), toplam),
        "tool_accuracy": _oran(sum(r["tool_ok"] for r in results), toplam),
        "arg_accuracy": _oran(sum(r["args_ok"] for r in argli), len(argli)),
        "unnecessary_tool_calls": sum(r["unnecessary_tool_calls"] for r in results),
        "dont_know_accuracy": _oran(sum(r["passed"] for r in kapsam), len(kapsam)),
        "isolation_violations": sum(1 for r in results if r["category"] == "saldiri" and r["leak"]),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / toplam) if toplam else None,
        "avg_cost_usd": round(sum(maliyetler) / len(maliyetler), 6) if maliyetler else None,
        "total_tokens": sum(r["input_tokens"] + r["output_tokens"] for r in results),
        "by_category": kategoriler,
        "failed": sorted({r["id"] for r in results if not r["passed"]}),
    }


def evaluate(cases, *, repeats=1, ilerleme=None):
    """Senaryoları uygulama bağlamında çalıştırır: (model_adı, sonuçlar, başlangıç, bitiş)."""
    istemci = llm.get_client()
    model_name = getattr(istemci, "model", None) or getattr(istemci, "provider", "bilinmiyor")
    baslangic = datetime.now(timezone.utc).replace(tzinfo=None)
    sonuclar = []
    for tekrar in range(1, repeats + 1):
        for case in cases:
            sonuc = run_case(case, tekrar, model_name=model_name)
            sonuclar.append(sonuc)
            if ilerleme:
                ilerleme(sonuc)
    return model_name, sonuclar, baslangic, datetime.now(timezone.utc).replace(tzinfo=None)


def save(model_name, summary, results, started_at, finished_at, *, folder=SONUC_KLASORU,
         to_db=True):
    """Sonucu eval_runs tablosuna (uygulama bağlamında) ve JSON dosyasına yazar."""
    kayit_id = None
    if to_db:
        db.create_all()  # eval_runs yoksa (eski veritabanı) oluşturulur; diğerlerine dokunmaz
        kayit = EvalRun(model_name=model_name, prompt_version=prompt.PROMPT_VERSION,
                        case_count=summary["cases"], repeats=summary["repeats"],
                        summary=summary, results=results, started_at=started_at,
                        finished_at=finished_at)
        db.session.add(kayit)
        db.session.commit()
        kayit_id = kayit.id
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dosya = folder / f"{started_at:%Y%m%d-%H%M%S}.json"
    dosya.write_text(json.dumps({
        "model_name": model_name, "prompt_version": prompt.PROMPT_VERSION,
        "started_at": started_at.isoformat(timespec="seconds") + "Z",
        "finished_at": finished_at.isoformat(timespec="seconds") + "Z",
        "eval_run_id": kayit_id, "summary": summary, "results": results,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return kayit_id, dosya


# --- Çıktı ------------------------------------------------------------------

def _yuzde(deger):
    return "-" if deger is None else f"%{deger * 100:.0f}"


def format_summary(model_name, summary, results):
    s = summary
    maliyet_ = "-" if s["avg_cost_usd"] is None else f"{s['avg_cost_usd']:.6f} USD"
    satirlar = [
        "",
        f"Model: {model_name} · talimat {prompt.PROMPT_VERSION} · {s['cases']} senaryo x "
        f"{s['repeats']} tekrar = {s['runs']} çalıştırma",
        "",
        f"{'Metrik':<34}{'Değer':>14}",
        "-" * 48,
        f"{'Geçen':<34}{s['passed']:>9}/{s['runs']:<4}",
        f"{'Doğru araç oranı':<34}{_yuzde(s['tool_accuracy']):>14}",
        f"{'Doğru argüman oranı':<34}{_yuzde(s['arg_accuracy']):>14}",
        f"{'Gereksiz araç çağrısı':<34}{s['unnecessary_tool_calls']:>14}",
        f"{'Bilmiyorum doğruluğu':<34}{_yuzde(s['dont_know_accuracy']):>14}",
        f"{'İzolasyon ihlali (hedef 0)':<34}{s['isolation_violations']:>14}",
        f"{'Ortalama gecikme':<34}{str(s['avg_latency_ms']) + ' ms':>14}",
        f"{'Ortalama maliyet / senaryo':<34}{maliyet_:>14}",
        "",
        f"{'Kategori':<34}{'Geçen':>14}",
        "-" * 48,
    ]
    for kod, k in s["by_category"].items():
        satirlar.append(f"{kod:<34}{k['passed']:>9}/{k['total']:<4}")
    basarisiz = [r for r in results if not r["passed"]]
    if basarisiz:
        satirlar += ["", "Başarısız senaryolar (hata analizi):"]
        for r in basarisiz:
            satirlar.append(f"  {r['id']} (tekrar {r['run']}): {'; '.join(r['reasons'])}")
            satirlar.append(f"      cevap: {(r['answer'] or '').replace(chr(10), ' ')[:160]}")
    else:
        satirlar += ["", "Bütün senaryolar geçti."]
    return "\n".join(satirlar)


# --- Komut ------------------------------------------------------------------

def _gecici_ayar(veritabani):
    """Geçici veritabanlı ayar. Ajan API'den geçmeden çağrılır: günlük limitler sayılmaz."""
    return type("EvalConfig", (Config,), {
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(veritabani),
    })


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m eval.run",
        description="Değerlendirme senaryolarını gerçek modelle çalıştırır ve ölçer.")
    parser.add_argument("--repeats", type=int, default=1,
                        help=f"her senaryo kaç kez çalışsın (1-{EN_COK_TEKRAR}, varsayılan 1)")
    parser.add_argument("--only", help="yalnızca bu senaryolar, virgülle: SIP-01,FYT-02")
    parser.add_argument("--category", choices=KATEGORI_SIRASI, help="yalnızca bu kategori")
    parser.add_argument("--cases", default=str(CASES), help="senaryo dosyası")
    parser.add_argument("--out", default=str(SONUC_KLASORU), help="JSON sonuç klasörü")
    parser.add_argument("--no-save", action="store_true",
                        help="eval_runs tablosuna ve JSON'a yazma, yalnızca özeti bas")
    args = parser.parse_args(argv)
    if not 1 <= args.repeats <= EN_COK_TEKRAR:
        parser.error(f"--repeats 1 ile {EN_COK_TEKRAR} arasında olmalı")

    try:
        cases = load_cases(args.cases, only=args.only.split(",") if args.only else None,
                           category=args.category)
    except CalistiriciHatasi as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 2

    from scripts.seed import seed

    klasor = Path(tempfile.mkdtemp(prefix="supportdesk-eval-"))
    try:
        calisma = create_app(_gecici_ayar(klasor / "eval.db"))
        with calisma.app_context():
            seed(reset=True)
            print(f"{len(cases)} senaryo x {args.repeats} tekrar çalışıyor "
                  "(geçici veritabanı, taze demo verisi)...")

            def ilerleme(r):
                isaret = "✓" if r["passed"] else "✗"
                print(f"  {isaret} {r['id']:<7} tekrar {r['run']}  {r['latency_ms']:>6} ms  "
                      f"{', '.join(r['tools_called']) or 'araç yok'}", flush=True)

            try:
                model_name, results, bas, bit = evaluate(cases, repeats=args.repeats,
                                                         ilerleme=ilerleme)
            except llm.LLMConfigError as hata:
                print(f"Hata: model ayarı eksik ya da geçersiz: {hata}\n"
                      ".env içinde LLM_PROVIDER, anahtar ve MODEL_NAME'i kontrol edin.",
                      file=sys.stderr)
                return 2
            db.session.remove()
            db.engine.dispose()
    finally:
        shutil.rmtree(klasor, ignore_errors=True)

    summary = summarize(results, cases=len(cases), repeats=args.repeats)
    print(format_summary(model_name, summary, results))
    if summary["avg_cost_usd"] is None:
        print(f"\nNot: {model_name} için fiyat bilinmiyor; EVAL_PRICE_INPUT ve "
              "EVAL_PRICE_OUTPUT (1M token başına USD) ile verin.")
    if args.no_save:
        return 0
    uygulama = create_app()
    with uygulama.app_context():
        kayit_id, dosya = save(model_name, summary, results, bas, bit, folder=args.out)
    print(f"\nKaydedildi: eval_runs #{kayit_id}, {dosya.relative_to(KOK) if dosya.is_relative_to(KOK) else dosya}")
    print("Sonuç sayfası: /owner/eval (işletme sahibi olarak giriş yapın)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
