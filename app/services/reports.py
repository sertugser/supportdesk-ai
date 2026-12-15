"""Rapor: cevaplanamayan ve yönlendirilen sorular (SD-11/D).

Son RAPOR_GUN gündeki her müşteri sorusu, o turda asistanın yaptıklarına göre
sınıflanır (öncelik sırasıyla):
- hata: döngü durdu, müşteriye güvenli mesaj gitti (agent/loop.py) ya da model hata
  verdi ve soru hiç cevaplanmadı (CEVAPSIZ_DAKIKA'dan eski, cevapsız soru).
- bilgi_yok: bilgi araması sonuç bulamadı.
- destek_kaydi: soru destek kaydına yönlendirildi (create_ticket başarılı).
- kapsam_disi: asistan konunun kapsamı dışında olduğunu söyledi.
- bilgi_yok: araç çağrılmadan cevap "bilmiyorum / bilgi yok" diyor.
Diğer sorular cevaplanmış sayılır ve rapora girmez.

Benzer sorular basitçe gruplanır: bilgi aramasındaki Türkçe kök çıkarma
(search_knowledge.tokens) ile kök kümelerinin Jaccard benzerliği.
"""
import re
from datetime import timedelta

from ..agent.tools.search_knowledge import normalize, tokens
from ..extensions import db
from ..models import Message
from ..models.base import utcnow
from ._scope import require_id

RAPOR_GUN = 30
CEVAPSIZ_DAKIKA = 2  # bundan yeni cevapsız soru hâlâ işleniyor olabilir
EN_COK_MESAJ = 5000
BENZERLIK = 0.5
NEDENLER = {
    "hata": "Hata",
    "bilgi_yok": "Bilgi yok",
    "destek_kaydi": "Destek kaydına yönlendirildi",
    "kapsam_disi": "Kapsam dışı",
}
# Normalize edilmiş cevap metninde aranır (küçük harf, noktalama yok).
_BILGI_YOK = re.compile(
    r"bilmiyorum|bilgim yok|bilgi bulama|bilgi bulunm|bilgi yer almıyor|bilgi yok|"
    r"kayıtlı bir bilgi|bilgiye sahip değil|bilgi veremiyorum|net bir bilgi")
_KAPSAM_DISI = re.compile(
    r"yardımcı olamıyorum|yardımcı olamam|yalnızca .{0,80}(ilgili|yardımcı olabil)|"
    r"kapsam(ım)? dışı|"
    r"konusunda yardımcı olabil(iyorum|irim) ama")


def _neden(cevap, araclar, guvenli):
    metin = normalize(cevap)
    if any(cevap.startswith(m) for m in guvenli):
        return "hata"
    if any(ad == "search_knowledge" and sonuc.get("ok")
           and (sonuc.get("data") or {}).get("found") is False for ad, sonuc in araclar):
        return "bilgi_yok"
    if any(ad == "create_ticket" and sonuc.get("ok") for ad, sonuc in araclar):
        return "destek_kaydi"
    # "Yalnızca ... yardımcı olabilirim, hava durumu hakkında bilgi veremem" kapsam dışıdır;
    # bu yüzden kapsam ifadesi "bilgi yok" ifadesinden önce bakılır.
    if _KAPSAM_DISI.search(metin):
        return "kapsam_disi"
    if _BILGI_YOK.search(metin):
        return "bilgi_yok"
    return None


def unanswered(*, business_id, days=RAPOR_GUN):
    """Cevaplanamayan ya da yönlendirilen sorular, yeniden eskiye:
    [{"soru", "tarih", "neden", "konusma_id", "cevap"}]"""
    business_id = require_id(business_id, "business_id")
    from ..agent.loop import GUVENLI_MESAJLAR  # döngü servisleri kullanır: döngüsel içe aktarma olmasın

    baslangic = utcnow() - timedelta(days=days)
    mesajlar = (db.session.query(Message)
                .filter(Message.business_id == business_id, Message.created_at >= baslangic)
                .order_by(Message.id.desc()).limit(EN_COK_MESAJ).all())
    mesajlar.sort(key=lambda m: (m.conversation_id, m.id))  # sınır en yeni mesajları tutar
    satirlar, tur = [], None

    cevapsiz_siniri = utcnow() - timedelta(minutes=CEVAPSIZ_DAKIKA)

    def kapat():
        if tur and tur["soru"] is not None:
            if tur["cevap"]:
                neden = _neden(tur["cevap"], tur["araclar"], GUVENLI_MESAJLAR)
            else:
                neden = "hata" if tur["soru"].created_at < cevapsiz_siniri else None
            if neden:
                satirlar.append({"soru": tur["soru"].content, "tarih": tur["soru"].created_at,
                                 "neden": neden, "konusma_id": tur["soru"].conversation_id,
                                 "cevap": tur["cevap"]})

    for m in mesajlar:
        if m.role == "user" or tur is None or m.conversation_id != tur["konusma"]:
            kapat()
            tur = {"konusma": m.conversation_id, "soru": m if m.role == "user" else None,
                   "araclar": [], "cevap": ""}
            continue
        if m.role == "tool":
            tur["araclar"].append((m.tool_name, m.tool_result if isinstance(m.tool_result, dict)
                                   else {}))
        elif m.role == "assistant" and not m.tool_name and m.content:
            tur["cevap"] = m.content  # düzeltilen cevap varsa son cevap geçerlidir
    kapat()
    satirlar.sort(key=lambda s: s["tarih"], reverse=True)
    return satirlar


def _benzer(a, b):
    return bool(a and b) and len(a & b) / len(a | b) >= BENZERLIK


def group_questions(satirlar):
    """Benzer soruları gruplar; en çok sorulan önce:
    [{"soru" (en son soruluş), "sayi", "son_tarih", "nedenler", "konusma_id", "ornekler"}]"""
    gruplar = []
    for satir in satirlar:  # yeniden eskiye
        kokler = set(tokens(satir["soru"]))
        grup = next((g for g in gruplar if _benzer(kokler, g["kokler"])), None)
        if grup is None:
            gruplar.append({"kokler": kokler, "soru": satir["soru"], "sayi": 1,
                            "son_tarih": satir["tarih"], "nedenler": [satir["neden"]],
                            "konusma_id": satir["konusma_id"], "ornekler": []})
            continue
        grup["sayi"] += 1
        if satir["neden"] not in grup["nedenler"]:
            grup["nedenler"].append(satir["neden"])
        if satir["soru"] != grup["soru"] and satir["soru"] not in grup["ornekler"]:
            grup["ornekler"].append(satir["soru"])
    for grup in gruplar:
        del grup["kokler"]
        grup["ornekler"] = grup["ornekler"][:3]
    return sorted(gruplar, key=lambda g: (-g["sayi"], -g["son_tarih"].timestamp()))
