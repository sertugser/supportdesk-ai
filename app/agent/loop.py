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

Model hatası (LLMError) yakalanmaz: API uydurma cevap üretmeden 503 döner.
"""
import json
import logging
import re
import time

from flask import current_app

from ..extensions import db
from ..models import Message, Ticket
from ..services import conversations
from . import llm, prompt
from .tools import registry

log = logging.getLogger(__name__)

_BILET_ONERISI = " İsterseniz sizin için bir destek kaydı açabilirim; işletme size dönüş yapar."
_ILETISIM_ONERISI = " Lütfen işletmeyle doğrudan iletişime geçin."
_HATA = "Bu isteği şu an tamamlayamadım."
_DONGU = "Bu isteği otomatik olarak çözemedim."
_SURE = "Cevabı hazırlamak beklenenden uzun sürdü, işlemi durdurdum."
_BOS = "Bu soruya şu an cevap veremiyorum."
# Döngünün durduğu durumlarda müşteriye giden metinler; rapor (SD-11/D) bunları "hata" sayar.
GUVENLI_MESAJLAR = (_HATA, _DONGU, _SURE, _BOS)

_DUZELTME_NOTU = (
    "(Sistem notu, müşteri yazmadı) Destek kaydı açtığını ya da talebi ilettiğini "
    "söyledin ama create_ticket aracını çağırmadın; kayıt açılmadı. Kayıt gerekiyorsa "
    "şimdi create_ticket aracını çağır. Gerekmiyorsa kayıt açtığını söylemeden "
    "cevabını yeniden yaz.")
_DUZELTME_NOTU_ARACSIZ = (
    "(Sistem notu, müşteri yazmadı) Destek kaydı açtığını ya da talebi ilettiğini "
    "söyledin ama bu işletmede destek kaydı aracı yok; kayıt açılmadı. Kayıt açtığını "
    "söylemeden cevabını yeniden yaz ve müşteriyi işletmeyle doğrudan iletişime yönlendir.")

# Neden kodları log ve test içindir; müşteriye yalnızca metin gider.
DURMA_NEDENLERI = ("tur_siniri", "tekrar_eden_arac", "arac_hatasi", "sure", "bos_cevap",
                   "dogrulanmamis_kayit")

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


def _kucult(metin):
    return metin.replace("I", "ı").replace("İ", "i").lower()


def kayit_iddiasi_var_mi(metin):
    """Metin, yapılmış bir destek kaydı işlemi iddia ediyor mu?"""
    metin = _kucult(metin)
    return bool(_KAYIT_IDDIASI.search(metin) or _ILETIM_IDDIASI.search(metin))


def _guvenli_mesaj(business, ana_metin):
    acik = {arac.name for arac in registry.enabled_tools(business)}
    return ana_metin + (_BILET_ONERISI if "create_ticket" in acik else _ILETISIM_ONERISI)


def _gecmis(business, customer, conversation):
    """Önceki turların yalnızca soru ve nihai cevap metinleri; son mesaj bu soru.

    Eski turların araç adımları geri gönderilmez (llm.py: düşünce imzası yalnızca
    aynı turda geçerlidir); token tasarrufu da sağlar.
    """
    limit = current_app.config.get("LLM_HISTORY_LIMIT") or 8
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
    sistem = prompt.build_system_prompt(business)
    araclar = registry.tool_specs(business)
    mesajlar = _gecmis(business, customer, conversation)
    if not mesajlar or mesajlar[-1] != llm.user_message(message):
        mesajlar.append(llm.user_message(message))  # kayıt sırası beklenmedik olsa da soru gider

    kayit = _Kayitci(business, conversation)
    kullanilan, gorulen, hata_sayisi = [], set(), 0
    kayit_acildi, uyarildi = False, False
    bilet_acik = "create_ticket" in {a["name"] for a in araclar}
    konusma_id = conversation.id
    onceden_kayit_var = db.session.query(Ticket.id).filter_by(
        business_id=business.id, conversation_id=konusma_id).first() is not None

    def dur(neden, metin):
        log.warning("Ajan durdu: %s (işletme %s, konuşma %s)", neden, business.id,
                    conversation.id)
        metin = _guvenli_mesaj(business, metin)
        kayit.son(metin)
        db.session.flush()
        return metin, kullanilan

    for _tur in range(en_cok_tur):
        if time.monotonic() - baslangic > butce:
            return dur("sure", _SURE)
        cevap = istemci.complete(system=sistem, messages=mesajlar, tools=araclar)
        kayit.model(cevap)

        if not cevap.tool_calls:
            metin = cevap.text.strip()
            if not metin:
                return dur("bos_cevap", _BOS)
            if not kayit_acildi and not onceden_kayit_var and kayit_iddiasi_var_mi(metin):
                if uyarildi:
                    return dur("dogrulanmamis_kayit", _HATA)
                uyarildi = True
                log.warning("Model aracı çağırmadan kayıt açtığını söyledi (konuşma %s)",
                            konusma_id)
                not_ = _DUZELTME_NOTU if bilet_acik else _DUZELTME_NOTU_ARACSIZ
                mesajlar += [cevap.message, llm.system_note(not_)]
                continue
            db.session.flush()
            return metin, kullanilan

        mesajlar.append(cevap.message)
        db.session.commit()  # araç hata verip oturumu geri alırsa önceki adımlar kalsın
        for cagri in cevap.tool_calls:
            anahtar = _anahtar(cagri)
            if anahtar in gorulen:
                return dur("tekrar_eden_arac", _DONGU)
            gorulen.add(anahtar)
            arac_baslangic = time.monotonic()
            sonuc = registry.execute(cagri.name, cagri.args, business=business,
                                     customer_id=customer.id, conversation_id=conversation.id)
            kayit.arac(cagri, sonuc, int((time.monotonic() - arac_baslangic) * 1000))
            db.session.commit()
            if cagri.name == "create_ticket" and sonuc["ok"]:
                kayit_acildi = True
            if cagri.name not in kullanilan:
                kullanilan.append(cagri.name)
            if not sonuc["ok"]:
                hata_sayisi += 1
                if hata_sayisi > 1:
                    return dur("arac_hatasi", _HATA)
            mesajlar.append(llm.tool_result_message(cagri, sonuc))

    return dur("tur_siniri", _DONGU)
