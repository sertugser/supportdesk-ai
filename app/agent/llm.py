"""LLM istemci sarmalayıcı (SD-05/A): tek arayüz, birden çok sağlayıcı.

LLM_PROVIDER ayarı seçer:
- anthropic: Claude (ya da ANTHROPIC_BASE_URL ile Anthropic uyumlu bir sunucu)
- gemini: Google AI Studio anahtarıyla Gemini (OpenAI uyumlu uç noktası)
- openai: OpenAI uyumlu her sunucu; OpenRouter ya da kendi vLLM/Ollama sunucunuz

Ajan döngüsü yalnızca şunları kullanır: get_client().complete(system, messages,
tools), user_message, tool_result_message ve cevaptaki .message. Araçlar
{"name", "description", "input_schema"} sözlükleridir.

response.message sağlayıcının ham cevabını da taşır; aynı turda geçmişe olduğu
gibi eklenmelidir (Gemini araç çağrısının "düşünce imzası"nı geri ister).
Veritabanından kurulan eski turlara yalnızca soru ve cevap metinlerini koyun.
"""
import json
import logging
import time
import uuid
from dataclasses import dataclass

import anthropic
import httpx2 as httpx
from flask import current_app

log = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
# sağlayıcı -> (anahtar ayarı, varsayılan model)
_SAGLAYICILAR = {
    "anthropic": ("ANTHROPIC_API_KEY", "claude-haiku-5-5"),
    "gemini": ("GEMINI_API_KEY", "gemini-flash-lite-latest"),
    "openai": ("LLM_API_KEY", None),
}
_TEKRAR_EDILEN = {429, 500, 502, 503, 504, 529}
# Sunucu doğrulaması için olan, modele gönderilmesi gerekmeyen şema alanları.
_SUNUCU_ALANLARI = ("additionalProperties", "maxLength")


class LLMError(Exception):
    """Model cevabı alınamadı. Müşteriye user_message gösterilir, cevap uydurulmaz."""

    user_message = ("Yapay zekâ servisi şu an kullanılamıyor. "
                    "Lütfen biraz sonra tekrar deneyin.")


class LLMConfigError(LLMError):
    """Eksik ya da geçersiz ayar/anahtar."""


class LLMQuotaError(LLMError):
    """Kota ya da hız sınırı aşıldı."""


class LLMNetworkError(LLMError):
    """Sunucuya ulaşılamadı, zaman aşımı ya da sunucu hatası."""


class LLMResponseError(LLMError):
    """İstek reddedildi ya da cevap beklenen biçimde değil."""


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    text: str
    tool_calls: list
    message: dict  # geçmişe eklenecek asistan mesajı
    input_tokens: int
    output_tokens: int
    duration_ms: int
    model: str


def user_message(text):
    return {"role": "user", "content": text}


def system_note(text):
    """Döngünün modele verdiği not (ör. düzeltme). Sağlayıcıya kullanıcı mesajı olarak
    gider ama müşteri sorusu sayılmaz: recent_messages kesiti nottan başlamaz."""
    return {"role": "user", "content": text, "note": True}


def tool_result_message(call, result):
    return {"role": "tool", "tool_call_id": call.id, "name": call.name,
            "content": json.dumps(result, ensure_ascii=False, separators=(",", ":"))}


def recent_messages(messages, limit):
    """Token tasarrufu: müşterinin son sorusuna kadarki son `limit` mesaj ve süren tur.

    Kesit her zaman bir müşteri mesajıyla başlar (araç sonucu yalnız kalmaz).
    Başlangıç son soruya göre seçilir, turun araç adımları sayılmaz: sağlayıcı
    düşünce imzasını önceki mesajlara bağlar, tur ortasında baştan mesaj atılırsa
    isteği HTTP 400 ile reddeder.
    """
    sorular = [i for i, m in enumerate(messages) if m["role"] == "user" and not m.get("note")]
    if not sorular or sorular[-1] < limit:
        return messages
    son = sorular[-1]
    return messages[next(i for i in sorular if i > son - limit):]


def _yalin_sema(sema):
    """Şemanın kopyasını yalnızca sunucuda kullanılan alanlar olmadan döndürür."""
    yalin = {k: v for k, v in sema.items() if k not in _SUNUCU_ALANLARI}
    if "properties" in yalin:
        yalin["properties"] = {ad: _yalin_sema(alt) for ad, alt in yalin["properties"].items()}
    return yalin


class _Client:
    provider = ""
    history_limit = 8

    def _cevap(self, baslangic, text, tool_calls, raw, input_tokens, output_tokens):
        sure = int((time.monotonic() - baslangic) * 1000)
        log.info("LLM %s/%s: %d ms, %d girdi ve %d çıktı token",
                 self.provider, self.model, sure, input_tokens, output_tokens)
        mesaj = {"role": "assistant", "content": text, "tool_calls": tool_calls,
                 "provider": self.provider, "raw": raw}
        return LLMResponse(text, tool_calls, mesaj, input_tokens, output_tokens, sure, self.model)


class OpenAICompatClient(_Client):
    def __init__(self, *, provider, model, api_key, base_url, timeout=30, retries=2,
                 max_tokens=1024, history_limit=8, http=None, sleep=time.sleep):
        self.provider, self.model, self.api_key = provider, model, api_key
        self.base_url = base_url.rstrip("/")
        self.retries, self.max_tokens = retries, max_tokens
        self.history_limit = history_limit
        self._http = http or httpx.Client(timeout=timeout)
        self._sleep = sleep

    def complete(self, *, system, messages, tools=()):
        govde = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system}]
            + [self._cevir(m) for m in recent_messages(messages, self.history_limit)],
        }
        if tools:
            govde["tools"] = [
                {"type": "function", "function": {
                    "name": t["name"], "description": t["description"],
                    "parameters": _yalin_sema(t["input_schema"])}}
                for t in tools
            ]
        baslangic = time.monotonic()
        veri = self._gonder(govde)
        try:
            ham = veri["choices"][0]["message"]
            text = ham.get("content") or ""
            raw = {"role": "assistant", "content": ham.get("content")}
            if ham.get("extra_content"):
                raw["extra_content"] = ham["extra_content"]
            calls = []
            for istek in ham.get("tool_calls") or []:
                kimlik = istek.get("id") or f"call_{uuid.uuid4().hex}"
                raw.setdefault("tool_calls", []).append({**istek, "id": kimlik})
                calls.append(ToolCall(kimlik, istek["function"]["name"],
                                      _argumanlar(istek["function"].get("arguments"))))
            kullanim = veri.get("usage") or {}
            tokenlar = (int(kullanim.get("prompt_tokens") or 0),
                        int(kullanim.get("completion_tokens") or 0))
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as hata:
            raise LLMResponseError("Sağlayıcı beklenmeyen biçimde cevap verdi.") from hata
        return self._cevap(baslangic, text, calls, raw, *tokenlar)

    def _cevir(self, m):
        if m["role"] == "tool":
            return {"role": "tool", "tool_call_id": m["tool_call_id"], "name": m["name"],
                    "content": m["content"]}
        if m["role"] == "assistant":
            if m.get("provider") == self.provider:
                return m["raw"]
            sonuc = {"role": "assistant", "content": m.get("content") or ""}
            if m.get("tool_calls"):
                sonuc["tool_calls"] = [
                    {"id": c.id, "type": "function", "function": {
                        "name": c.name,
                        "arguments": json.dumps(c.args, ensure_ascii=False)}}
                    for c in m["tool_calls"]
                ]
            return sonuc
        return {"role": m["role"], "content": m["content"]}

    def _gonder(self, govde):
        basliklar = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        for deneme in range(self.retries + 1):
            try:
                cevap = self._http.post(f"{self.base_url}/chat/completions",
                                        json=govde, headers=basliklar)
            except httpx.TransportError as hata:
                sorun = LLMNetworkError(f"Sunucuya ulaşılamadı: {type(hata).__name__}")
            else:
                if cevap.status_code == 200:
                    try:
                        return cevap.json()
                    except ValueError as hata:
                        raise LLMResponseError("Cevap JSON değil.") from hata
                sorun = _durum_hatasi(cevap.status_code, _hata_metni(cevap))
                if cevap.status_code not in _TEKRAR_EDILEN:
                    raise sorun
            if deneme < self.retries:
                self._sleep(2 ** deneme)
        raise sorun


def _argumanlar(ham):
    """Modelin argüman metnini sözlüğe çevirir; bozuksa boş (araç eksik bilgiyi sorar)."""
    try:
        deger = json.loads(ham or "{}")
    except (TypeError, ValueError):
        return {}
    return deger if isinstance(deger, dict) else {}


def _hata_metni(cevap):
    try:
        veri = cevap.json()
        veri = veri[0] if isinstance(veri, list) else veri  # Gemini liste döndürebiliyor
        return str(veri["error"]["message"])[:300]
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _durum_hatasi(kod, metin):
    if kod in (401, 403):
        sinif = LLMConfigError
    elif kod == 429:
        sinif = LLMQuotaError
    elif kod >= 500:
        sinif = LLMNetworkError
    else:
        sinif = LLMResponseError
    return sinif(f"HTTP {kod}: {metin}")


class AnthropicClient(_Client):
    provider = "anthropic"

    def __init__(self, *, model, api_key, base_url=None, timeout=30, retries=2,
                 max_tokens=1024, history_limit=8, sdk=None):
        self.model, self.api_key, self.base_url = model, api_key, base_url
        self.max_tokens, self.history_limit = max_tokens, history_limit
        # Zaman aşımı ve üstel beklemeli yeniden deneme SDK'nındır.
        self._sdk = sdk or anthropic.Anthropic(
            api_key=api_key, base_url=base_url, timeout=timeout, max_retries=retries)

    def complete(self, *, system, messages, tools=()):
        istek = {"model": self.model, "max_tokens": self.max_tokens, "system": system,
                 "messages": self._cevir(recent_messages(messages, self.history_limit))}
        if tools:
            istek["tools"] = [{**t, "input_schema": _yalin_sema(t["input_schema"])}
                              for t in tools]
        baslangic = time.monotonic()
        try:
            cevap = self._sdk.messages.create(**istek)
        except anthropic.APIConnectionError as hata:  # zaman aşımı dahil
            raise LLMNetworkError("Sunucuya ulaşılamadı.") from hata
        except anthropic.APIStatusError as hata:
            raise _durum_hatasi(hata.status_code, "") from hata
        raw = [b.model_dump(exclude_none=True) for b in cevap.content]
        text = "".join(b.text for b in cevap.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input))
                 for b in cevap.content if b.type == "tool_use"]
        return self._cevap(baslangic, text, calls, raw,
                           cevap.usage.input_tokens, cevap.usage.output_tokens)

    def _cevir(self, messages):
        sonuc = []
        for m in messages:
            if m["role"] == "tool":
                blok = {"type": "tool_result", "tool_use_id": m["tool_call_id"],
                        "content": m["content"]}
                # Art arda gelen araç sonuçları tek kullanıcı mesajında gider.
                if sonuc and sonuc[-1]["role"] == "user" and isinstance(sonuc[-1]["content"], list):
                    sonuc[-1]["content"].append(blok)
                else:
                    sonuc.append({"role": "user", "content": [blok]})
            elif m["role"] == "assistant" and m.get("provider") == self.provider:
                sonuc.append({"role": "assistant", "content": m["raw"]})
            elif m["role"] == "assistant" and m.get("tool_calls"):
                sonuc.append({"role": "assistant", "content": [
                    {"type": "tool_use", "id": c.id, "name": c.name, "input": c.args}
                    for c in m["tool_calls"]]})
            else:
                sonuc.append({"role": m["role"], "content": m["content"]})
        return sonuc


def create_client(config):
    """Ayarlardan istemci kurar; eksik ayarda LLMConfigError."""
    saglayici = config.get("LLM_PROVIDER") or "anthropic"
    if saglayici not in _SAGLAYICILAR:
        raise LLMConfigError(f"LLM_PROVIDER geçersiz: {saglayici!r}. "
                             f"Seçenekler: {', '.join(_SAGLAYICILAR)}")
    anahtar_adi, varsayilan_model = _SAGLAYICILAR[saglayici]
    model = config.get("MODEL_NAME") or varsayilan_model
    if not model:
        raise LLMConfigError("LLM_PROVIDER=openai için MODEL_NAME gerekli.")
    anahtar = config.get(anahtar_adi) or ""
    adres = config.get("LLM_BASE_URL") if saglayici == "openai" else None
    # Kendi sunucunuz anahtarsız olabilir; hazır servisler anahtar ister.
    if not anahtar and not adres:
        raise LLMConfigError(f"{anahtar_adi} tanımlı değil. .env dosyasına ekleyin.")
    ortak = {
        "model": model, "api_key": anahtar,
        "timeout": config.get("LLM_TIMEOUT") or 30,
        "retries": config.get("LLM_MAX_RETRIES", 2),
        "max_tokens": config.get("LLM_MAX_TOKENS") or 1024,
        "history_limit": config.get("LLM_HISTORY_LIMIT") or 8,
    }
    if saglayici == "anthropic":
        return AnthropicClient(base_url=config.get("ANTHROPIC_BASE_URL") or None, **ortak)
    if saglayici == "gemini":
        return OpenAICompatClient(provider=saglayici, base_url=GEMINI_URL, **ortak)
    return OpenAICompatClient(provider=saglayici, base_url=adres or OPENROUTER_URL, **ortak)


def get_client():
    """Uygulamanın istemcisi. Testler app.extensions["llm"] yerine sahtesini koyar."""
    if "llm" not in current_app.extensions:
        current_app.extensions["llm"] = create_client(current_app.config)
    return current_app.extensions["llm"]
