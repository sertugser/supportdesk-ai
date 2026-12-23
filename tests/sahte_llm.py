"""Testler için sahte LLM istemcisi (SD-13/A). Gerçek API'ye istek atılmaz.

Kullanım:
    model = SahteModel(cevap(calls=[("get_order_status", {"reference_code": "PL-1"})]),
                       cevap("Siparişiniz kargoda."))
    app.extensions["llm"] = model      # ya da conftest'teki sahte_llm fixture'ı
"""
from app.agent import llm


def cevap(text="", calls=(), input_tokens=10, output_tokens=5):
    """Modelin bir turdaki cevabı: metin ve/veya araç çağrıları [(ad, argümanlar)]."""
    cagrilar = [llm.ToolCall(f"c{i}", ad, args) for i, (ad, args) in enumerate(calls)]
    mesaj = {"role": "assistant", "content": text, "tool_calls": cagrilar,
             "provider": "sahte", "raw": {"text": text}}
    return llm.LLMResponse(text, cagrilar, mesaj, input_tokens=input_tokens,
                           output_tokens=output_tokens, duration_ms=100, model="sahte-model")


class SahteModel:
    """Sırayla verilen cevapları döndürür; son cevap tükenmez. İstisna verilirse fırlatır."""

    provider = "sahte"

    def __init__(self, *cevaplar):
        self.cevaplar = list(cevaplar)
        self.istekler = []

    def complete(self, *, system, messages, tools=()):
        self.istekler.append({"system": system, "messages": list(messages),
                              "tools": [t["name"] for t in tools]})
        sonraki = self.cevaplar.pop(0) if len(self.cevaplar) > 1 else self.cevaplar[0]
        if isinstance(sonraki, Exception):
            raise sonraki
        return sonraki
