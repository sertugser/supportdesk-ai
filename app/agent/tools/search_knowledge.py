"""Araç: search_knowledge (SD-07/B), işletmenin SSS ve bilgi kayıtlarında arama.

Yalnızca oturumdaki işletmenin kayıtları aranır (services/knowledge). Anahtar
kelime tabanlı BM25 (rank-bm25) kullanılır; anlam araması yok, bilinçli olarak basit.

Türkçe için:
- Küçültme str.lower() ile yapılmaz: "İ".lower() "i̇" (noktalı iki karakter) verir,
  "I" ise "ı" olmalıdır. normalize() bunu doğru yapar.
- Noktalama atılır, çok sık geçen soru sözcükleri (ne, kadar, mı...) sayılmaz.
- Ekler için basit kök: sözcüğün ilk 5 harfi ("teslimat", "teslim" -> "tesli").
En iyi 3 sonuç skoruyla döner; hiçbiri eşiği geçmezse "bulunamadı". Hiç ortak
kökü olmayan kayıt skoru ne olursa olsun dönmez.
"""
import math
import re

from rank_bm25 import BM25Okapi

from ...services import knowledge
from ._result import ok

NAME = "search_knowledge"
DESCRIPTION = ("İşletmenin SSS ve bilgilerinde arar (teslim, kargo, iade, ödeme, çalışma "
               "saati vb.). İşletme bilgisi sorularında önce bunu çağır; sonuç yoksa "
               "bilmediğini söyle, uydurma.")
_SORGU_UZUNLUK = 300
INPUT_SCHEMA = {
    "type": "object",
    "properties": {"query": {"type": "string", "minLength": 1, "maxLength": _SORGU_UZUNLUK}},
    "required": ["query"],
    "additionalProperties": False,
}

EN_IYI = 3
ESIK = 0.5  # bu skorun altı "ilgisiz" sayılır
GORECE_ESIK = 0.3  # en iyi sonucun %30'undan zayıf ek sonuçlar gürültü sayılır
KOK_UZUNLUK = 5
_ICERIK_UZUNLUK = 800
_SOZCUK = re.compile(r"[0-9a-zçğıöşü]+")
# Neredeyse her soruda geçen, ayırt edici olmayan sözcükler (normalize edilmiş hâlleri).
DURAK_SOZCUKLER = frozenset("""
    acaba ama bana ben bir biraz bu da de daha diye en gibi hangi hem için ile kaç kadar
    mi mı mu mü misiniz mısınız musunuz ne neden nedir nasıl nerede o olan olur sizin siz
    şu ve var veya ya yok çok her hiç ise ki
""".split())

_BULUNAMADI = "Bu konuda kayıtlı bir bilgi bulamadım."


def normalize(metin):
    """Türkçe doğru küçültme ve noktalama temizliği."""
    metin = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    metin = metin.replace("̇", "")  # birleşik nokta (ör. dışarıda küçültülmüş İ)
    metin = metin.replace("â", "a").replace("î", "i").replace("û", "u")
    return " ".join(_SOZCUK.findall(metin))


def tokens(metin):
    """Arama için kökler: durak sözcükler atılır, sözcük ilk KOK_UZUNLUK harfe indirilir."""
    return [s[:KOK_UZUNLUK] for s in normalize(metin).split() if s not in DURAK_SOZCUKLER]


class _BM25(BM25Okapi):
    """BM25Okapi, ama idf her zaman pozitif: log(1 + (N - n + 0.5) / (n + 0.5)).

    rank-bm25'in idf'i birkaç kayıtlı işletmede (ör. tek SSS) negatif çıkar ve
    doğru eşleşme sıfırın altında kalır. Bu biçim Lucene'in kullandığıdır.
    """

    def _calc_idf(self, nd):
        for sozcuk, sayi in nd.items():
            self.idf[sozcuk] = math.log(1 + (self.corpus_size - sayi + 0.5) / (sayi + 0.5))


def search(kayitlar, sorgu, en_iyi=EN_IYI, esik=ESIK):
    """[(kayıt, skor)] en iyi önce; eşiği geçmeyen ve hiç ortak kökü olmayan atılır."""
    sorgu_kokleri = tokens(sorgu)
    if not kayitlar or not sorgu_kokleri:
        return []
    # Başlık iki kez yazılır: başlıktaki eşleşme içerikteki eşleşmeden ağır basar.
    belgeler = [tokens(k.title) * 2 + tokens(k.content) for k in kayitlar]
    skorlar = _BM25(belgeler).get_scores(sorgu_kokleri)
    sorgu_kumesi = set(sorgu_kokleri)
    # Az kayıtlı işletmede idf düşük kalır (tek SSS'de "iade" 0,3 civarı); başlıkla
    # eşleşen kayıt bu yüzden eşikten bağımsız kabul edilir.
    sonuc = [
        (kayit, float(skor)) for kayit, belge, skor in zip(kayitlar, belgeler, skorlar)
        if sorgu_kumesi & set(belge)
        and (skor >= esik or sorgu_kumesi & set(tokens(kayit.title)))
    ]
    sonuc.sort(key=lambda x: (-x[1], x[0].id))
    if sonuc:
        sonuc = [(k, skor) for k, skor in sonuc if skor >= sonuc[0][1] * GORECE_ESIK]
    return sonuc[:en_iyi]


def run(args, *, business_id, **_context):
    sorgu = args.get("query") or ""
    bulunan = search(knowledge.list_entries(business_id=business_id), sorgu)
    if not bulunan:
        return ok({"found": False, "results": []}, _BULUNAMADI)
    sonuclar = [{"title": k.title, "content": k.content[:_ICERIK_UZUNLUK],
                 "score": round(skor, 3)} for k, skor in bulunan]
    return ok({"found": True, "results": sonuclar},
              f"İlgili bilgi: {bulunan[0][0].title}.")
