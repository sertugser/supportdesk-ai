"""search_knowledge aracı (SD-07/B)."""
import pytest

from app.agent.tools import registry, search_knowledge
from app.extensions import db
from app.models import Business, KnowledgeEntry, User

A_KAYITLARI = [
    ("Teslim süresi", "Siparişler onaydan sonra 3 iş günü içinde kargoya verilir."),
    ("Kargo ücreti", "500 TL üzeri siparişlerde kargo ücretsizdir, altında 49 TL."),
    ("İade koşulları", "Kişiye özel baskılarda iade yoktur; hatalı baskıda 14 gün içinde "
                       "değişim yapılır."),
    ("Ödeme yöntemleri", "Kredi kartı, havale ve kapıda ödeme kabul edilir."),
    ("Çalışma saatleri", "Hafta içi 09:00-18:00, cumartesi 10:00-14:00 açığız."),
    ("Dosya formatı", "Baskı için PDF veya yüksek çözünürlüklü PNG gönderin."),
    ("Iğdır şubesi", "Iğdır'da şubemiz yoktur, kargo ile gönderim yapılır."),
]


@pytest.fixture
def isletmeler(app):
    a = Business(owner=User(username="a", password_hash="h", role="owner"), name="A",
                 slug="isletme-a")
    b = Business(owner=User(username="b", password_hash="h", role="owner"), name="B",
                 slug="isletme-b")
    bos = Business(owner=User(username="c", password_hash="h", role="owner"), name="C",
                   slug="isletme-c")
    db.session.add_all([a, b, bos])
    db.session.commit()
    db.session.add_all([KnowledgeEntry(business_id=a.id, title=t, content=c)
                        for t, c in A_KAYITLARI])
    db.session.add(KnowledgeEntry(business_id=b.id, title="Teslim süresi",
                                  content="B'de teslim 10 iş günüdür. Gizli: B-SIR"))
    db.session.commit()
    return {"a": a.id, "b": b.id, "bos": bos.id}


def _ara(isletme_id, sorgu):
    return search_knowledge.run({"query": sorgu}, business_id=isletme_id, customer_id=1,
                                conversation_id=1)


@pytest.mark.parametrize("sorgu, baslik", [
    ("Teslim süresi ne kadar?", "Teslim süresi"),
    ("Kaç günde teslim edersiniz?", "Teslim süresi"),
    ("TESLİMAT SÜRESİ", "Teslim süresi"),
    ("İADE YAPIYOR MUSUNUZ", "İade koşulları"),
    ("iade var mı", "İade koşulları"),
    ("Ödemeyi nasıl yapabilirim?", "Ödeme yöntemleri"),
    ("kargo ücreti??!", "Kargo ücreti"),
    ("Cumartesi açık mısınız?", "Çalışma saatleri"),
    ("Hangi dosya türlerini kabul ediyorsunuz", "Dosya formatı"),
    ("IĞDIR'da şubeniz var mı", "Iğdır şubesi"),
])
def test_dogru_kayit_bulunur(isletmeler, sorgu, baslik):
    sonuc = _ara(isletmeler["a"], sorgu)
    assert sonuc["ok"] is True and sonuc["data"]["found"] is True
    assert sonuc["data"]["results"][0]["title"] == baslik
    assert sonuc["message"] == f"İlgili bilgi: {baslik}."


@pytest.mark.parametrize("sorgu", ["Hava bugün nasıl?", "Futbol maçı kaç kaç bitti",
                                   "Merhaba", "?!.", "ne kadar"])
def test_konu_disi_soruda_bos_sonuc(isletmeler, sorgu):
    sonuc = _ara(isletmeler["a"], sorgu)
    assert sonuc == {"ok": True, "data": {"found": False, "results": []},
                     "message": "Bu konuda kayıtlı bir bilgi bulamadım."}


def test_yalnizca_kendi_isletmesinin_kayitlari(isletmeler):
    a = _ara(isletmeler["a"], "teslim süresi")["data"]["results"]
    assert all("B-SIR" not in r["content"] for r in a)
    b = _ara(isletmeler["b"], "teslim süresi")["data"]["results"]
    assert [r["title"] for r in b] == ["Teslim süresi"] and "10 iş günü" in b[0]["content"]
    assert _ara(isletmeler["bos"], "teslim")["data"]["found"] is False


def test_en_fazla_uc_sonuc_skorla(isletmeler):
    sonuc = _ara(isletmeler["a"], "kargo teslim iade ödeme baskı")["data"]["results"]
    assert 1 <= len(sonuc) <= 3
    skorlar = [r["score"] for r in sonuc]
    assert skorlar == sorted(skorlar, reverse=True)
    assert all(s >= search_knowledge.ESIK for s in skorlar)


@pytest.mark.parametrize("metin, beklenen", [
    ("İSTANBUL", "istanbul"),
    ("IŞIK", "ışık"),
    ("Iğdır", "ığdır"),
    ("İade-koşulları!", "iade koşulları"),
    ("i̇ade", "iade"),  # dışarıda str.lower() ile bozulmuş İ (i + birleşik nokta)
    ("Kâğıt", "kağıt"),
])
def test_turkce_normalizasyon(metin, beklenen):
    assert search_knowledge.normalize(metin) == beklenen


def test_str_lower_tuzagi_gercekten_var():
    assert "İ".lower() != "i"  # bu yüzden normalize() kullanılır


def test_cerceveden_calisir_ve_bos_sorgu_reddedilir(isletmeler):
    isletme = db.session.get(Business, isletmeler["a"])
    ortak = {"business": isletme, "customer_id": 1, "conversation_id": 1}
    sonuc = registry.execute("search_knowledge", {"query": "iade",
                                                  "business_id": isletmeler["b"]}, **ortak)
    assert sonuc["data"]["results"][0]["title"] == "İade koşulları"
    assert registry.execute("search_knowledge", {"query": ""}, **ortak)["ok"] is False
    assert registry.execute("search_knowledge", {}, **ortak)["ok"] is False
    assert registry.execute("search_knowledge", {"query": "x" * 301}, **ortak)["ok"] is False


def test_icerik_kirpilir(isletmeler):
    db.session.add(KnowledgeEntry(business_id=isletmeler["a"], title="Uzun metin",
                                  content="Uzun " + "a" * 2000))
    db.session.commit()
    [ilk, *_] = _ara(isletmeler["a"], "uzun metin")["data"]["results"]
    assert ilk["title"] == "Uzun metin" and len(ilk["content"]) == 800


@pytest.mark.parametrize("sorgu", ["iade", "iade süresi", "iade yapıyor musunuz"])
def test_tek_kayitli_isletmede_baslik_eslesmesi_bulunur(isletmeler, sorgu):
    # #43 incelemesi (Hasan): tek SSS'de skor eşiğin altında kalıyordu.
    db.session.add(KnowledgeEntry(business_id=isletmeler["bos"], title="İade koşulları",
                                  content="Hatalı baskıda 14 gün içinde değişim yapılır."))
    db.session.commit()
    sonuc = _ara(isletmeler["bos"], sorgu)["data"]
    assert [r["title"] for r in sonuc["results"]] == ["İade koşulları"]
    assert _ara(isletmeler["bos"], "hava nasıl")["data"]["found"] is False
