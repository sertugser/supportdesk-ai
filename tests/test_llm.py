"""LLM istemci sarmalayıcı testleri (SD-05/A). Gerçek API'ye istek atılmaz."""
import json
import logging
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from app.agent import llm

ARAC = {
    "name": "get_order_status",
    "description": "Sipariş durumu",
    "input_schema": {"type": "object", "properties": {"reference_code": {"type": "string"}}},
}
IMZA = {"google": {"thought_signature": "imza-123"}}


def _openai_cevabi(content=None, tool_calls=None):
    mesaj = {"role": "assistant", "content": content}
    if tool_calls:
        mesaj["tool_calls"] = tool_calls
    return {"choices": [{"message": mesaj}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7}}


def _arac_istegi(args='{"reference_code": "PL-1"}', **ek):
    return {"id": "c1", "type": "function",
            "function": {"name": "get_order_status", "arguments": args}, **ek}


class Sunucu:
    """Sırayla verilen cevapları döndüren sahte HTTP sunucusu."""

    def __init__(self, *cevaplar):
        self.cevaplar = list(cevaplar)
        self.istekler = []
        self.beklemeler = []

    def __call__(self, istek):
        self.istekler.append(istek)
        cevap = self.cevaplar.pop(0) if len(self.cevaplar) > 1 else self.cevaplar[0]
        if isinstance(cevap, Exception):
            raise cevap
        if isinstance(cevap, int):
            return httpx.Response(cevap, json={"error": {"message": "sunucu hatasi"}})
        return httpx.Response(200, json=cevap)

    def istemci(self, retries=2, provider="gemini"):
        return llm.OpenAICompatClient(
            provider=provider, model="deneme-model", api_key="gizli-anahtar",
            base_url="https://ornek.test/v1/", retries=retries,
            http=httpx.Client(transport=httpx.MockTransport(self)),
            sleep=self.beklemeler.append,
        )

    def govde(self, sira=-1):
        return json.loads(self.istekler[sira].content)


def _sor(istemci, mesajlar=None, tools=(ARAC,)):
    return istemci.complete(system="Sen asistansın.",
                            messages=mesajlar or [llm.user_message("Siparişim nerede?")],
                            tools=tools)


# --- OpenAI uyumlu (Gemini, OpenRouter, kendi sunucu) ------------------------

def test_istek_bicimi_ve_metin_cevabi():
    sunucu = Sunucu(_openai_cevabi("Merhaba"))
    cevap = _sor(sunucu.istemci())

    istek = sunucu.istekler[0]
    assert str(istek.url) == "https://ornek.test/v1/chat/completions"
    assert istek.headers["authorization"] == "Bearer gizli-anahtar"
    govde = sunucu.govde()
    assert govde["model"] == "deneme-model"
    assert govde["messages"] == [
        {"role": "system", "content": "Sen asistansın."},
        {"role": "user", "content": "Siparişim nerede?"},
    ]
    assert govde["tools"][0]["function"]["name"] == "get_order_status"
    assert govde["tools"][0]["function"]["parameters"] == ARAC["input_schema"]
    assert (cevap.text, cevap.tool_calls) == ("Merhaba", [])
    assert (cevap.input_tokens, cevap.output_tokens) == (11, 7)
    assert cevap.duration_ms >= 0


def test_arac_yoksa_tools_gonderilmez():
    sunucu = Sunucu(_openai_cevabi("ok"))
    _sor(sunucu.istemci(), tools=())
    assert "tools" not in sunucu.govde()


def test_arac_istegi_ve_ikinci_turda_dusunce_imzasi_korunur():
    sunucu = Sunucu(_openai_cevabi(tool_calls=[_arac_istegi(extra_content=IMZA)]),
                    _openai_cevabi("Kargoda."))
    istemci = sunucu.istemci()
    gecmis = [llm.user_message("PL-1 nerede?")]
    ilk = _sor(istemci, gecmis)
    cagri = ilk.tool_calls[0]
    assert (cagri.id, cagri.name, cagri.args) == ("c1", "get_order_status", {"reference_code": "PL-1"})

    gecmis += [ilk.message, llm.tool_result_message(cagri, {"ok": True, "message": "Kargoda"})]
    assert _sor(istemci, gecmis).text == "Kargoda."

    _, _, asistan, sonuc = sunucu.govde()["messages"]
    assert asistan["tool_calls"][0]["extra_content"] == IMZA
    assert sonuc["role"] == "tool"
    assert sonuc["tool_call_id"] == "c1"
    assert json.loads(sonuc["content"]) == {"ok": True, "message": "Kargoda"}


@pytest.mark.parametrize("args", ["bozuk{", "[1, 2]", "", None])
def test_bozuk_arac_argumani_bos_sozluk_olur(args):
    sunucu = Sunucu(_openai_cevabi(tool_calls=[_arac_istegi(args)]))
    assert _sor(sunucu.istemci()).tool_calls[0].args == {}


def test_kimliksiz_arac_istegine_kimlik_verilir():
    sunucu = Sunucu(_openai_cevabi(tool_calls=[_arac_istegi() | {"id": ""}]))
    cevap = _sor(sunucu.istemci())
    assert cevap.tool_calls[0].id
    assert cevap.message["raw"]["tool_calls"][0]["id"] == cevap.tool_calls[0].id


def test_gecici_hatada_artan_beklemeyle_yeniden_dener():
    sunucu = Sunucu(503, httpx.ConnectError("yok"), _openai_cevabi("tamam"))
    assert _sor(sunucu.istemci()).text == "tamam"
    assert len(sunucu.istekler) == 3
    assert sunucu.beklemeler == [1, 2]


@pytest.mark.parametrize("cevap,hata,deneme", [
    (429, llm.LLMQuotaError, 3),
    (503, llm.LLMNetworkError, 3),
    (httpx.ReadTimeout("gec"), llm.LLMNetworkError, 3),
    (401, llm.LLMConfigError, 1),
    (400, llm.LLMResponseError, 1),
    ({"beklenmeyen": True}, llm.LLMResponseError, 1),
])
def test_hata_siniflari(cevap, hata, deneme):
    sunucu = Sunucu(cevap)
    with pytest.raises(hata) as bilgi:
        _sor(sunucu.istemci())
    assert len(sunucu.istekler) == deneme
    assert "kullanılamıyor" in bilgi.value.user_message
    assert "gizli-anahtar" not in str(bilgi.value)


def test_logda_sure_ve_token_var_icerik_yok(caplog):
    with caplog.at_level(logging.INFO, logger="app.agent.llm"):
        _sor(Sunucu(_openai_cevabi("cok gizli cevap")).istemci(),
             [llm.user_message("cok gizli soru")])
    assert "11" in caplog.text and "7" in caplog.text and "deneme-model" in caplog.text
    assert "gizli" not in caplog.text


# --- Anthropic ---------------------------------------------------------------

class Blok(SimpleNamespace):
    def model_dump(self, **_):
        return dict(vars(self))


class SahteSDK:
    def __init__(self, sonuc):
        self.sonuc = sonuc
        self.istekler = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.istekler.append(kw)
        if isinstance(self.sonuc, Exception):
            raise self.sonuc
        return self.sonuc


def _claude(sdk):
    return llm.AnthropicClient(model="claude-deneme", api_key="x", sdk=sdk)


def test_anthropic_arac_istegi_ve_sonuc_bicimi():
    sdk = SahteSDK(SimpleNamespace(
        content=[Blok(type="text", text="Bakıyorum."),
                 Blok(type="tool_use", id="t1", name="get_order_status",
                      input={"reference_code": "PL-1"})],
        usage=SimpleNamespace(input_tokens=5, output_tokens=3)))
    istemci = _claude(sdk)
    gecmis = [llm.user_message("PL-1?")]
    ilk = _sor(istemci, gecmis)
    assert ilk.text == "Bakıyorum."
    assert ilk.tool_calls[0].args == {"reference_code": "PL-1"}
    assert (ilk.input_tokens, ilk.output_tokens) == (5, 3)

    cagri = ilk.tool_calls[0]
    _sor(istemci, gecmis + [ilk.message, llm.tool_result_message(cagri, {"ok": True}),
                            llm.tool_result_message(cagri, {"ok": False})])
    gonderilen = sdk.istekler[-1]
    assert gonderilen["system"] == "Sen asistansın."
    assert gonderilen["tools"] == [ARAC]
    assert [m["role"] for m in gonderilen["messages"]] == ["user", "assistant", "user"]
    assert gonderilen["messages"][1]["content"][1]["type"] == "tool_use"
    assert [b["type"] for b in gonderilen["messages"][2]["content"]] == ["tool_result"] * 2


def _durum_hatasi(sinif, kod):
    istek = httpx.Request("POST", "https://ornek.test")
    return sinif("hata", response=httpx.Response(kod, request=istek), body=None)


@pytest.mark.parametrize("sdk_hatasi,beklenen", [
    (anthropic.APIConnectionError(request=httpx.Request("POST", "https://ornek.test")),
     llm.LLMNetworkError),
    (_durum_hatasi(anthropic.RateLimitError, 429), llm.LLMQuotaError),
    (_durum_hatasi(anthropic.AuthenticationError, 401), llm.LLMConfigError),
    (_durum_hatasi(anthropic.InternalServerError, 500), llm.LLMNetworkError),
    (_durum_hatasi(anthropic.BadRequestError, 400), llm.LLMResponseError),
])
def test_anthropic_hata_siniflari(sdk_hatasi, beklenen):
    with pytest.raises(beklenen):
        _sor(_claude(SahteSDK(sdk_hatasi)))


# --- Ayarlardan istemci seçimi ----------------------------------------------

def _ayar(**kw):
    return {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": "g",
            "LLM_API_KEY": "o", **kw}


@pytest.mark.parametrize("saglayici,sinif,model,adres,anahtar", [
    ("gemini", llm.OpenAICompatClient, "gemini-flash-lite-latest",
     "https://generativelanguage.googleapis.com/v1beta/openai", "g"),
    ("openai", llm.OpenAICompatClient, "qwen/deneme", "https://openrouter.ai/api/v1", "o"),
])
def test_saglayici_secimi(saglayici, sinif, model, adres, anahtar):
    ayar = _ayar(LLM_PROVIDER=saglayici)
    if saglayici == "openai":
        ayar["MODEL_NAME"] = model
    istemci = llm.create_client(ayar)
    assert isinstance(istemci, sinif)
    assert (istemci.model, istemci.base_url, istemci.api_key) == (model, adres, anahtar)


def test_varsayilan_saglayici_anthropic():
    istemci = llm.create_client(_ayar())
    assert isinstance(istemci, llm.AnthropicClient)
    assert istemci.model == "claude-haiku-5-5"


def test_kendi_sunucu_anahtarsiz_olabilir():
    istemci = llm.create_client(_ayar(LLM_PROVIDER="openai", LLM_API_KEY="", MODEL_NAME="qwen",
                                      LLM_BASE_URL="http://10.0.0.5:8000/v1"))
    assert istemci.base_url == "http://10.0.0.5:8000/v1"


@pytest.mark.parametrize("ayar", [
    {"LLM_PROVIDER": "yok-boyle"},
    {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": ""},
    {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": ""},
    {"LLM_PROVIDER": "openai"},                     # MODEL_NAME yok
    {"LLM_PROVIDER": "openai", "MODEL_NAME": "q", "LLM_API_KEY": ""},  # OpenRouter anahtar ister
])
def test_eksik_ayarda_anlasilir_hata(ayar):
    with pytest.raises(llm.LLMConfigError):
        llm.create_client(_ayar(**ayar))


def test_testlerde_sahte_istemci_takilabilir(app):
    sahte = object()
    app.extensions["llm"] = sahte
    assert llm.get_client() is sahte


@pytest.mark.parametrize("anahtar", ["GEMINI_API_KEY", "LLM_API_KEY"])
def test_yeni_anahtarlar_logda_maskelenir(app, anahtar):
    from app.errors import gizle

    app.config[anahtar] = "uzun-gizli-deger-42"
    assert gizle("k=uzun-gizli-deger-42") == "k=[gizlendi]"


def test_kisa_yer_tutucu_anahtar_logu_bozmaz(app):
    from app.errors import gizle

    app.config["LLM_API_KEY"] = "ollama"
    assert gizle("ollama sunucusu kapali") == "ollama sunucusu kapali"


# --- token tasarrufu ---------------------------------------------------------

def _tur(n):
    return [llm.user_message(f"soru {n}"),
            {"role": "assistant", "content": f"cevap {n}"}]


def _gonderilen_sorular(mesajlar, limit):
    sunucu = Sunucu(_openai_cevabi("ok"))
    istemci = sunucu.istemci()
    istemci.history_limit = limit
    _sor(istemci, mesajlar)
    return [m["content"] for m in sunucu.govde()["messages"][1:]]


def test_gecmisin_yalnizca_son_mesajlari_gider():
    mesajlar = _tur(1) + _tur(2) + _tur(3) + [llm.user_message("soru 4")]
    assert _gonderilen_sorular(mesajlar, 3) == ["soru 3", "cevap 3", "soru 4"]


def test_kirpma_hep_musteri_mesajiyla_baslar():
    mesajlar = _tur(1) + _tur(2) + [llm.user_message("soru 3")]
    assert _gonderilen_sorular(mesajlar, 4) == ["soru 2", "cevap 2", "soru 3"]


def test_suren_tur_limitten_uzunsa_bolunmez():
    cagri = llm.ToolCall("c1", "get_order_status", {})
    mesajlar = _tur(1) + [
        llm.user_message("soru 2"),
        {"role": "assistant", "content": "", "tool_calls": [cagri]},
        llm.tool_result_message(cagri, {"ok": True}),
    ]
    assert _gonderilen_sorular(mesajlar, 1)[0] == "soru 2"
    assert len(_gonderilen_sorular(mesajlar, 1)) == 3


def test_arac_sonucu_bosluksuz_json():
    cagri = llm.ToolCall("c1", "x", {})
    assert llm.tool_result_message(cagri, {"a": 1, "b": "ş"})["content"] == '{"a":1,"b":"ş"}'


def test_yalnizca_sunucuda_kullanilan_sema_alanlari_gonderilmez():
    arac = {**ARAC, "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["reference_code"],
        "properties": {"reference_code": {"type": "string", "maxLength": 50}}}}
    sunucu = Sunucu(_openai_cevabi("ok"))
    _sor(sunucu.istemci(), tools=(arac,))
    assert sunucu.govde()["tools"][0]["function"]["parameters"] == {
        "type": "object", "required": ["reference_code"],
        "properties": {"reference_code": {"type": "string"}}}
    # Asıl şema değişmez: sunucu doğrulaması onu kullanacak.
    assert arac["input_schema"]["additionalProperties"] is False
    assert arac["input_schema"]["properties"]["reference_code"]["maxLength"] == 50

    sdk = SahteSDK(SimpleNamespace(content=[], usage=SimpleNamespace(input_tokens=1,
                                                                     output_tokens=1)))
    _sor(_claude(sdk), tools=(arac,))
    assert "additionalProperties" not in sdk.istekler[0]["tools"][0]["input_schema"]


def test_cikti_ve_gecmis_siniri_ayardan():
    istemci = llm.create_client(_ayar(LLM_PROVIDER="gemini", LLM_HISTORY_LIMIT=4,
                                      LLM_MAX_TOKENS=300))
    assert (istemci.history_limit, istemci.max_tokens) == (4, 300)
    assert llm.create_client(_ayar()).history_limit == 8


def test_varsayilan_cikti_tavani(app):
    assert app.config["LLM_MAX_TOKENS"] <= 1024
    assert app.config["LLM_HISTORY_LIMIT"] == 20
