"""Ajan döngüsü (SD-05/D): çok adımlı araç kullanımı ve güvenlik sınırları.

run_agent(business, customer, conversation, message) -> (cevap, kullanılan_araçlar)
sözleşmesi sohbet API'sinindir (app/blueprints/chat.py). Müşteri mesajı
çağrılmadan önce kaydedilmiştir; bu modül asistan ve araç adımlarını messages
tablosuna ekler. Araç çalıştırılmadan önce o ana kadarki adımlar commit edilir:
araç veritabanı hatası verip oturum geri alınsa da kayıtlar kaybolmaz. Son
cevabın commit'i API'nindir.

Döngü: modele gönder -> araç isterse çalıştır -> sonucu geri ver -> nihai
cevap gelene kadar sürdür. Sınırlar:
- en fazla AGENT_MAX_TURNS model çağrısı (varsayılan 5),
- aynı araç aynı argümanlarla ikinci kez istenirse dur,
- araç hatası modele bir kez geri verilir; ikinci hatada güvenli mesajla bitir,
- toplam süre AGENT_TIME_BUDGET_S'yi aşarsa kesinti mesajıyla bitir.
Sınırlardan birine takılınca müşteri uydurma cevap değil, güvenli bir mesaj ve
(araç açıksa) destek kaydı önerisi alır.

Kayıt iddiası denetimi: model aracı çağırmadan "destek kaydınızı açtım" derse
cevap müşteriye gitmez; modele bir kez düzeltme notu verilir (aracı çağır ya da
cevabı düzelt). Yine aynısını yaparsa güvenli mesajla bitirilir.

Sipariş iddiası denetimi: siparişi ya da iptali yalnızca müşterinin onay düğmesi
gerçekleştirir (services/chat_orders.py). Model bunu yapılmış gibi yazarsa ve veri
doğrulamıyorsa cevap gitmez: özet hazırsa düğmeyi gösteren sabit metin gider, değilse
modele düzeltme notu verilir.

Model hatası (LLMError) yakalanmaz: API uydurma cevap üretmeden 503 döner.
"""
import json
import logging
import re
import time
from dataclasses import replace

from flask import current_app

from ..extensions import db
from ..models import Message, Ticket
from ..services import conversations, orders
from . import llm, prompt
from .tools import registry

log = logging.getLogger(__name__)

_BILET_ONERISI = " İsterseniz sizin için bir destek kaydı açabilirim; işletme size dönüş yapar."
_ILETISIM_ONERISI = " Lütfen işletmeyle doğrudan iletişime geçin."
HATA = "Bu isteği şu an tamamlayamadım."
DONGU = "Bu isteği otomatik olarak çözemedim."
SURE = "Cevabı hazırlamak beklenenden uzun sürdü, işlemi durdurdum."
BOS = "Bu soruya şu an cevap veremiyorum."
# Döngünün durduğu durumlarda müşteriye giden metinler; rapor (SD-11/D) bunları "hata" sayar.
GUVENLI_MESAJLAR = (HATA, DONGU, SURE, BOS)

_DUZELTME_NOTU = (
    "(Sistem notu, müşteri yazmadı) Destek kaydı açtığını ya da talebi ilettiğini "
    "söyledin ama create_ticket aracını çağırmadın; kayıt açılmadı. Kayıt gerekiyorsa "
    "şimdi create_ticket aracını çağır. Gerekmiyorsa kayıt açtığını söylemeden "
    "cevabını yeniden yaz.")
_DUZELTME_NOTU_ARACSIZ = (
    "(Sistem notu, müşteri yazmadı) Destek kaydı açtığını ya da talebi ilettiğini "
    "söyledin ama bu işletmede destek kaydı aracı yok; kayıt açılmadı. Kayıt açtığını "
    "söylemeden cevabını yeniden yaz ve müşteriyi işletmeyle doğrudan iletişime yönlendir.")

_SIPARIS_NOTU = (
    "(Sistem notu, müşteri yazmadı) Siparişin alındığını ya da iptal edildiğini söyledin ama "
    "böyle bir işlem yapılmadı. Müşteri yeni sipariş ya da iptal istiyorsa ilgili aracı çağır; "
    "var olan siparişini soruyorsa sipariş durumu aracını çağır. İkisi de değilse bunu "
    "söylemeden cevabını yeniden yaz.")
_ONAY_BEKLIYOR = {
    "prepare_order": "Sipariş özetiniz hazır. Aşağıdaki \"Siparişi onayla\" düğmesine "
                     "bastığınızda siparişiniz oluşur.",
    "cancel_order": "İptal özetiniz hazır. Aşağıdaki \"İptali onayla\" düğmesine bastığınızda "
                    "siparişiniz iptal edilir.",
}

# Neden kodları log ve test içindir; müşteriye yalnızca metin gider.
DURMA_NEDENLERI = ("tur_siniri", "tekrar_eden_arac", "arac_hatasi", "sure", "bos_cevap",
                   "dogrulanmamis_kayit", "dogrulanmamis_siparis")

# "kaydınız açıldı", "talebinizi ilettim" gibi yapılmış iş iddiaları. "açabilirim",
# "açmamı ister misiniz" gibi öneriler eşleşmez.
_YAPILDI = r"(?!\s+(?:olma|olmal|gerek))"  # "iletilmiş olması gerekir" bilgi cümlesidir
_KAYIT_IDDIASI = re.compile(
    r"(kayd|kayıt|talep|talebi|bilet|şikayet|şikâyet)\w*\s+(?:\S+\s+){0,4}?"
    r"(aç(ıyorum|tım|tık|ıyoruz|ıldı|ılmıştır|ılmış|ılıyor)"
    r"|oluştur(uyorum|dum|duk|uyoruz|uldu|ulmuştur|ulmuş|uluyor)"
    r"|ilet(iyorum|tim|tik|iyoruz|ildi|ilmiştir|ilmiş)"
    r"|bildir(iyorum|dim|dik|iyoruz|ildi|ilmiştir|ilmiş))\b" + _YAPILDI
)
# "Durumu yetkililere ilettim", "ekibimize bildirdim": alıcı belirtilerek yapılmış iletim.
# Alıcı şartı "siparişiniz kargoya iletildi" gibi cümleleri dışarıda tutar.
_ILETIM_IDDIASI = re.compile(
    r"(yetkili|ekib|ekip|işletme|birim|departman|sorumlu|müdür)\w*\s+(?:\S+\s+){0,3}?"
    r"(ilet(iyorum|tim|tik|iyoruz|ildi|ilmiştir|ilmiş)"
    r"|bildir(iyorum|dim|dik|iyoruz|ildi|ilmiştir|ilmiş))\b" + _YAPILDI
)


_EN_COK_SONUC = 6  # talimata eklenen önceki araç sonucu

# "Siparişinizi oluşturdum", "siparişiniz iptal edildi". "Sipariş özetinizi oluşturdum",
# "siparişiniz kargoya verildi" ve "onaylandıktan sonra" eşleşmez.
_ARA = r"\w*\s+(?:(?!özet|taslak|iptal)\S+\s+){0,4}?"
_SIPARIS_IDDIASI = re.compile(
    r"sipariş" + _ARA + r"(al(dım|dık|ındı|ınmıştır)|oluştur(dum|duk|uldu|ulmuştur)"
    r"|onayla(dım|dık|ndı|nmıştır)|kaydet(tim|tik)|kaydedil(di|miştir)|tamamla(dım|dık|ndı))\b"
    + _YAPILDI)
_IPTAL_IDDIASI = re.compile(
    r"(sipariş|pl-\d)\S*\s+(?:\S+\s+){0,4}?iptal\s+(et(tim|tik)|edil(di|miştir))\b" + _YAPILDI)
_KOD = re.compile(r"pl-\d{4}-\d+")


def _kucult(metin):
    return metin.replace("I", "ı").replace("İ", "i").lower()


def kayit_iddiasi_var_mi(metin):
    """Metin, yapılmış bir destek kaydı işlemi iddia ediyor mu?"""
    metin = _kucult(metin)
    return bool(_KAYIT_IDDIASI.search(metin) or _ILETIM_IDDIASI.search(metin))


def siparis_iddiasi_var_mi(metin):
    """Metin, yapılmış bir sipariş ya da iptal iddia ediyor mu? Veritabanına bakmaz."""
    metin = _kucult(metin)
    return bool(_IPTAL_IDDIASI.search(metin) or _SIPARIS_IDDIASI.search(metin))


def yanlis_siparis_iddiasi_mi(metin, *, business_id, customer_id, sorgulandi):
    """Metin, veritabanının doğrulamadığı bir sipariş ya da iptal iddia ediyor mu?

    sorgulandi: bu turda sipariş durumu aracı başarıyla çalıştı mı.
    """
    metin = _kucult(metin)
    iptal, siparis = _IPTAL_IDDIASI.search(metin), _SIPARIS_IDDIASI.search(metin)
    if not iptal and not siparis:
        return False
    musterinin = {s.reference_code.lower(): s.status for s in orders.list_customer_orders(
        business_id=business_id, customer_id=customer_id)}
    kodlar = _KOD.findall(metin)
    if iptal:
        durumlar = [musterinin.get(k) for k in kodlar] or list(musterinin.values())
        return "cancelled" not in durumlar
    return not sorgulandi and not any(k in musterinin for k in kodlar)


def guvenli_mesaj(business, ana_metin):
    acik = {arac.name for arac in registry.enabled_tools(business)}
    return ana_metin + (_BILET_ONERISI if "create_ticket" in acik else _ILETISIM_ONERISI)


def _gecmis(business, customer, conversation):
    """Önceki turların yalnızca soru ve nihai cevap metinleri; son mesaj bu soru.

    Eski turların araç adımları geri gönderilmez (llm.py: düşünce imzası yalnızca
    aynı turda geçerlidir); token tasarrufu da sağlar.
    """
    limit = current_app.config.get("LLM_HISTORY_LIMIT") or 20
    kayitlar = conversations.history(business_id=business.id, customer_id=customer.id,
                                     conversation_id=conversation.id, limit=limit * 3)
    mesajlar = []
    for kayit in kayitlar:
        if kayit.role == "user":
            mesajlar.append(llm.user_message(kayit.content))
        elif kayit.role == "assistant" and not kayit.tool_name and kayit.content:
            cevap = {"role": "assistant", "content": kayit.content}
            # Aynı turda düzeltilen bir cevap varsa yalnızca son cevap gider.
            if mesajlar and mesajlar[-1]["role"] == "assistant":
                mesajlar[-1] = cevap
            else:
                mesajlar.append(cevap)
    return mesajlar


def _onceki_sonuclar(business, conversation):
    """Bu konuşmada araçlardan başarıyla alınan son sonuçların kısa metinleri, eskiden yeniye."""
    kayitlar = (db.session.query(Message)
                .filter_by(business_id=business.id, conversation_id=conversation.id, role="tool")
                .order_by(Message.id.desc()).limit(_EN_COK_SONUC).all())
    return [_sonuc_metni(k) for k in reversed(kayitlar) if (k.tool_result or {}).get("ok")]


def _sonuc_metni(kayit):
    """Aracın müşteri mesajı ve varsa hesap adımları: model kendi verdiği dökümü tanısın."""
    adimlar = ((kayit.tool_result or {}).get("data") or {}).get("steps") or []
    return kayit.content + (f" Hesap: {'; '.join(map(str, adimlar))}" if adimlar else "")


# "Bu dökümü fiyat aracından almadım, yanlıştı": müşteriyi ilgilendirmez, çoğu kez doğru da değildir.
_ARAC_OZRU = re.compile(r"ara(ç|c)\w*\s+(?:\S+\s+){0,3}?(almadım|almamıştım|kullanmadım|çağırmadım|"
                        r"doğrulamadım|kontrol etmedim)", re.IGNORECASE)


def ozru_at(metin):
    """Araç kullanmadığı için özür dileyen paragrafı atar; başka paragraf yoksa metin kalır."""
    parcalar = metin.split("\n\n")
    kalan = [p for p in parcalar if not _ARAC_OZRU.search(p)]
    return "\n\n".join(kalan) if kalan and len(kalan) < len(parcalar) else metin


def _anahtar(cagri):
    return cagri.name, json.dumps(cagri.args, sort_keys=True, ensure_ascii=False, default=str)


class _Kayitci:
    """Döngünün her adımını messages tablosuna yazar."""

    def __init__(self, business, conversation):
        self.business_id, self.conversation_id = business.id, conversation.id

    def _ekle(self, **alanlar):
        db.session.add(Message(business_id=self.business_id,
                               conversation_id=self.conversation_id, **alanlar))

    def model(self, cevap):
        olcum = {"duration_ms": cevap.duration_ms, "input_tokens": cevap.input_tokens,
                 "output_tokens": cevap.output_tokens, "prompt_version": prompt.PROMPT_VERSION}
        if not cevap.tool_calls:
            self._ekle(role="assistant", content=cevap.text, **olcum)
            return
        # Her araç isteği ayrı satır; metin ve ölçüm ilk satırda.
        for sira, cagri in enumerate(cevap.tool_calls):
            ek = olcum if sira == 0 else {"prompt_version": prompt.PROMPT_VERSION}
            self._ekle(role="assistant", content=cevap.text if sira == 0 else "",
                       tool_name=cagri.name, tool_args=cagri.args, **ek)

    def arac(self, cagri, sonuc, sure_ms):
        self._ekle(role="tool", content=sonuc.get("message", ""), tool_name=cagri.name,
                   tool_args=cagri.args, tool_result=sonuc, duration_ms=sure_ms)

    def son(self, metin):
        self._ekle(role="assistant", content=metin, prompt_version=prompt.PROMPT_VERSION)


def run_agent(business, customer, conversation, message):
    """Müşterinin son mesajına cevap üretir: (cevap_metni, kullanılan_araç_adları)."""
    ayar = current_app.config
    en_cok_tur = ayar.get("AGENT_MAX_TURNS") or 5
    butce = ayar.get("AGENT_TIME_BUDGET_S") or 25
    baslangic = time.monotonic()

    istemci = llm.get_client()
    sistem = (prompt.build_system_prompt(business)
              + prompt.previous_results_block(_onceki_sonuclar(business, conversation)))
    araclar = registry.tool_specs(business)
    mesajlar = _gecmis(business, customer, conversation)
    if not mesajlar or mesajlar[-1] != llm.user_message(message):
        mesajlar.append(llm.user_message(message))  # kayıt sırası beklenmedik olsa da soru gider

    kayit = _Kayitci(business, conversation)
    kullanilan, gorulen, hata_sayisi = [], set(), 0
    kayit_acildi, uyarildi, sorgulandi, bekleyen = False, False, False, None
    bilet_acik = "create_ticket" in {a["name"] for a in araclar}
    konusma_id = conversation.id
    onceden_kayit_var = db.session.query(Ticket.id).filter_by(
        business_id=business.id, conversation_id=konusma_id).first() is not None

    def dur(neden, metin):
        log.warning("Ajan durdu: %s (işletme %s, konuşma %s)", neden, business.id,
                    conversation.id)
        metin = guvenli_mesaj(business, metin)
        kayit.son(metin)
        db.session.flush()
        return metin, kullanilan

    for _tur in range(en_cok_tur):
        if time.monotonic() - baslangic > butce:
            return dur("sure", SURE)
        try:
            cevap = istemci.complete(system=sistem, messages=mesajlar, tools=araclar)
        except llm.LLMResponseError:
            if _tur or len(mesajlar) < 2:
                raise
            # Sağlayıcı geçmişi reddettiyse sohbet kilitlenmesin: yalnızca son soruyla denenir.
            log.exception("Model konuşma geçmişini reddetti (konuşma %s)", conversation.id)
            mesajlar = mesajlar[-1:]
            cevap = istemci.complete(system=sistem, messages=mesajlar, tools=araclar)
        # Sohbet düz metin gösterir: talimata rağmen gelen kalın yazı işareti (**) atılır.
        cevap = replace(cevap, text=ozru_at((cevap.text or "").replace("**", "")))
        kayit.model(cevap)

        if not cevap.tool_calls:
            metin = cevap.text.strip()
            if not metin:
                return dur("bos_cevap", BOS)
            if not kayit_acildi and not onceden_kayit_var and kayit_iddiasi_var_mi(metin):
                if uyarildi:
                    return dur("dogrulanmamis_kayit", HATA)
                uyarildi = True
                log.warning("Model aracı çağırmadan kayıt açtığını söyledi (konuşma %s)",
                            konusma_id)
                not_ = _DUZELTME_NOTU if bilet_acik else _DUZELTME_NOTU_ARACSIZ
                mesajlar += [cevap.message, llm.system_note(not_)]
                continue
            if yanlis_siparis_iddiasi_mi(metin, business_id=business.id, customer_id=customer.id,
                                         sorgulandi=sorgulandi):
                log.warning("Model yapılmamış bir siparişi ya da iptali yapılmış gibi yazdı "
                            "(konuşma %s)", konusma_id)
                if bekleyen:
                    kayit.son(_ONAY_BEKLIYOR[bekleyen])
                    db.session.flush()
                    return _ONAY_BEKLIYOR[bekleyen], kullanilan
                if uyarildi:
                    return dur("dogrulanmamis_siparis", HATA)
                uyarildi = True
                mesajlar += [cevap.message, llm.system_note(_SIPARIS_NOTU)]
                continue
            db.session.flush()
            return metin, kullanilan

        mesajlar.append(cevap.message)
        db.session.commit()  # araç hata verip oturumu geri alırsa önceki adımlar kalsın
        for cagri in cevap.tool_calls:
            anahtar = _anahtar(cagri)
            if anahtar in gorulen:
                return dur("tekrar_eden_arac", DONGU)
            gorulen.add(anahtar)
            arac_baslangic = time.monotonic()
            sonuc = registry.execute(cagri.name, cagri.args, business=business,
                                     customer_id=customer.id, conversation_id=conversation.id)
            kayit.arac(cagri, sonuc, int((time.monotonic() - arac_baslangic) * 1000))
            db.session.commit()
            if cagri.name == "create_ticket" and sonuc["ok"]:
                kayit_acildi = True
            if cagri.name == "get_order_status" and sonuc["ok"]:
                sorgulandi = True
            if (cagri.name in _ONAY_BEKLIYOR and sonuc["ok"]
                    and (sonuc["data"] or {}).get("status") == "awaiting_confirmation"):
                bekleyen = cagri.name
            if cagri.name not in kullanilan:
                kullanilan.append(cagri.name)
            if not sonuc["ok"]:
                hata_sayisi += 1
                if hata_sayisi > 1:
                    return dur("arac_hatasi", HATA)
            mesajlar.append(llm.tool_result_message(cagri, sonuc))

    return dur("tur_siniri", DONGU)
