"""API anahtarıyla gelen genel sorular: müşterisi ve konuşması olmayan kısa ajan döngüsü.

Sohbetten (loop.py) farkı:
- Müşteri girişi yoktur, bu yüzden yalnızca GENEL_ARACLAR açılır. Sipariş, iptal ve destek
  kaydı araçları modele gösterilmez; model yine de isterse kayıt defteri çalıştırmaz.
- Her soru tek başınadır: geçmiş yoktur, messages tablosuna yazılmaz. Token kullanımı
  on_response ile çağırana bildirilir.
Tur, süre, tekrar eden araç ve araç hatası sınırları sohbettekiyle aynıdır.
"""
import json
import logging
import time
from dataclasses import dataclass

from flask import current_app

from . import llm, loop, prompt
from .tools import registry

log = logging.getLogger(__name__)

GENEL_ARACLAR = ("estimate_price", "search_knowledge", "suggest_products")

_DUZELTME_NOTU = (
    "(Sistem notu, müşteri yazmadı) Bir destek kaydı, sipariş ya da iptal işlemi yaptığını söyledin "
    "ama burada böyle bir işlem yapılamaz ve yapılmadı. Bunu söylemeden cevabını yeniden yaz; "
    "gerekirse müşteriyi işletmeyle doğrudan iletişime yönlendir.")


@dataclass(frozen=True)
class GenelIsletme:
    """İşletmenin talimat ve araçlar için gereken alanları; araçlar genel olanlarla sınırlı."""

    id: int
    name: str
    description: str
    tone: str
    working_hours: str
    never_rules: str
    routing_rules: str
    enabled_tools: tuple

    @classmethod
    def olustur(cls, business):
        acik = set(business.enabled_tools or ())
        return cls(business.id, business.name, business.description, business.tone,
                   business.working_hours, business.never_rules, business.routing_rules,
                   tuple(ad for ad in GENEL_ARACLAR if ad in acik))


def answer_question(business, question, *, on_response):
    """(cevap metni, kullanılan araçlar). Model hatasında LLMError yükselir.

    on_response(cevap): her model cevabından hemen sonra çağrılır (token kaydı).
    """
    ayar = current_app.config
    baslangic = time.monotonic()
    isletme = GenelIsletme.olustur(business)
    istemci = llm.get_client()
    sistem, araclar = prompt.build_system_prompt(isletme), registry.tool_specs(isletme)
    mesajlar = [llm.user_message(question)]
    kullanilan, gorulen, hata_sayisi, uyarildi = [], set(), 0, False

    def dur(neden, metin):
        log.warning("API ajanı durdu: %s (işletme %s)", neden, isletme.id)
        return loop.guvenli_mesaj(isletme, metin), kullanilan

    for _tur in range(ayar.get("AGENT_MAX_TURNS") or 5):
        if time.monotonic() - baslangic > (ayar.get("AGENT_TIME_BUDGET_S") or 25):
            return dur("sure", loop.SURE)
        cevap = istemci.complete(system=sistem, messages=mesajlar, tools=araclar)
        on_response(cevap)
        mesajlar.append(cevap.message)

        if not cevap.tool_calls:
            metin = loop.ozru_at((cevap.text or "").replace("**", "")).strip()
            if not metin:
                return dur("bos_cevap", loop.BOS)
            if not (loop.kayit_iddiasi_var_mi(metin) or loop.siparis_iddiasi_var_mi(metin)):
                return metin, kullanilan
            if uyarildi:
                return dur("dogrulanmamis_islem", loop.HATA)
            uyarildi = True
            mesajlar.append(llm.system_note(_DUZELTME_NOTU))
            continue

        for cagri in cevap.tool_calls:
            anahtar = cagri.name, json.dumps(cagri.args, sort_keys=True, default=str)
            if anahtar in gorulen:
                return dur("tekrar_eden_arac", loop.DONGU)
            gorulen.add(anahtar)
            sonuc = registry.execute(cagri.name, cagri.args, business=isletme,
                                     customer_id=None, conversation_id=None)
            if sonuc["ok"]:
                if cagri.name not in kullanilan:
                    kullanilan.append(cagri.name)
            else:
                hata_sayisi += 1
                if hata_sayisi > 1:
                    return dur("arac_hatasi", loop.HATA)
            mesajlar.append(llm.tool_result_message(cagri, sonuc))

    return dur("tur_siniri", loop.DONGU)
