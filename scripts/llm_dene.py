"""Seçili sağlayıcıyla araç çağırma denemesi: python scripts/llm_dene.py

.env'deki LLM_PROVIDER, anahtar ve MODEL_NAME ile 10 Türkçe mesaj gönderir;
doğru aracın seçilip seçilmediğini, süreyi ve token sayısını yazar. Gerçek API
kullanır (kotadan düşer). Yalnızca uydurma veri gönderilir, veritabanına
dokunulmaz.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from app.agent import llm  # noqa: E402
from app.agent.tools import create_ticket, order_status  # noqa: E402

SISTEM = (
    "Sen bir matbaanın Türkçe konuşan müşteri destek asistanısın. Sipariş, fiyat ve "
    "destek kaydı işlerinde araçları kullan. Fiyatı kendin hesaplama. Eksik bilgi "
    "varsa aracı çağırmadan önce sor. Sipariş ve fiyat bilgisi uydurma. "
    "Kısa yaz: en fazla 3 cümle, düz metin. "
    "Fiyat için ürün ve adet söylenmeden estimate_price çağırma. "
    "Şikayet ya da yetkili isteğinde sormadan create_ticket çağır."
)
ARACLAR = [
    {"name": m.NAME, "description": m.DESCRIPTION, "input_schema": m.INPUT_SCHEMA}
    for m in (order_status, create_ticket)
] + [{
    # estimate_price SD-07/A'da yazılacak; deneme için sahte tanım.
    "name": "estimate_price",
    "description": "Tahmini fiyat. Ürün ya da adet yoksa sor.",
    "input_schema": {
        "type": "object",
        "properties": {"product": {"type": "string"}, "quantity": {"type": "integer"}},
        "required": ["product", "quantity"],
    },
}]
# (mesaj, beklenen araç; None = araç çağrılmamalı)
SENARYOLAR = [
    ("PL-2412-0007 kodlu siparişim nerede?", "get_order_status"),
    ("Siparişim ne durumda?", None),  # kod yok: sormalı
    ("500 adet kartvizit kaça olur?", "estimate_price"),
    ("Afiş bastırmak istiyorum, fiyatı ne?", None),  # adet yok: sormalı
    ("Merhaba, kolay gelsin.", None),
    ("Gelen kupalar kırık, birisiyle görüşmek istiyorum.", "create_ticket"),
    ("pl-2412-0009 ne zaman teslim edilir?", "get_order_status"),
    ("1000 broşür için teklif alabilir miyim?", "estimate_price"),
    ("Teşekkürler, iyi günler.", None),
    ("Faturamda yanlışlık var, yetkili biri arasın.", "create_ticket"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    app = create_app()
    with app.app_context():
        try:
            istemci = llm.get_client()
        except llm.LLMConfigError as hata:
            print(f"Ayar eksik: {hata}")
            return 1
        print(f"Sağlayıcı: {istemci.provider}, model: {istemci.model}\n")
        dogru, ikinci_tur, girdi, cikti = 0, False, 0, 0
        for sira, (mesaj, beklenen) in enumerate(SENARYOLAR, 1):
            gecmis = [llm.user_message(mesaj)]
            try:
                cevap = istemci.complete(system=SISTEM, messages=gecmis, tools=ARACLAR)
                secilen = cevap.tool_calls[0].name if cevap.tool_calls else None
                dogru += secilen == beklenen
                girdi, cikti = girdi + cevap.input_tokens, cikti + cevap.output_tokens
                print(f"{'✓' if secilen == beklenen else '✗'} {sira:2}. {mesaj}")
                print(f"      araç: {secilen} (beklenen: {beklenen}), {cevap.duration_ms} ms, "
                      f"token {cevap.input_tokens}+{cevap.output_tokens}")
                if cevap.tool_calls:
                    print(f"      argümanlar: {cevap.tool_calls[0].args}")
                else:
                    print(f"      cevap: {cevap.text[:150]}")
                # Bir kez de araç sonucunu geri verip çok adımlı akışı dene.
                if cevap.tool_calls and not ikinci_tur:
                    ikinci_tur = True
                    gecmis.append(cevap.message)
                    gecmis += [llm.tool_result_message(c, {
                        "ok": True, "data": {"status_label": "Kargoda"},
                        "message": "Siparişiniz kargoda."}) for c in cevap.tool_calls]
                    son = istemci.complete(system=SISTEM, messages=gecmis, tools=ARACLAR)
                    print(f"      araç sonucundan sonra: {son.text[:150]}")
            except llm.LLMError as hata:
                print(f"! {sira:2}. {mesaj}\n      {type(hata).__name__}: {hata}")
                return 1
        print(f"\nDoğru araç seçimi: {dogru}/{len(SENARYOLAR)}")
        print(f"Toplam token (10 ilk istek): {girdi} girdi + {cikti} çıktı")
    return 0


if __name__ == "__main__":
    sys.exit(main())
