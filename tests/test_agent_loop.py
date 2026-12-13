"""Ajan döngüsü (SD-05/D). Model sahte: gerçek API'ye istek atılmaz."""
import logging

import pytest
from flask import g

from app.agent import llm, loop, prompt
from app.agent.tools import registry
from app.agent.tools._result import ok
from app.extensions import db
from app.models import Business, Conversation, KnowledgeEntry, Message, Order, Ticket
from app.services import conversations
from app.services.accounts import create_user

SIFRE = "Parola123!"


def _cevap(text="", calls=()):
    cagrilar = [llm.ToolCall(f"c{i}", ad, args) for i, (ad, args) in enumerate(calls)]
    mesaj = {"role": "assistant", "content": text, "tool_calls": cagrilar,
             "provider": "sahte", "raw": {"text": text}}
    return llm.LLMResponse(text, cagrilar, mesaj, 100, 10, 5, "sahte-model")


class SahteModel:
    """Sırayla verilen cevapları döndürür; son cevap tükenmez."""

    provider = "sahte"

    def __init__(self, *cevaplar):
        self.cevaplar = list(cevaplar)
        self.istekler = []

    def complete(self, *, system, messages, tools=()):
        self.istekler.append({"system": system, "messages": list(messages),
                              "tools": [t["name"] for t in tools]})
        cevap = self.cevaplar.pop(0) if len(self.cevaplar) > 1 else self.cevaplar[0]
        if isinstance(cevap, Exception):
            raise cevap
        return cevap


@pytest.fixture
def veri(app):
    sahip = create_user("sahip", SIFRE, "owner")
    baska_sahip = create_user("baska", SIFRE, "owner")
    musteri = create_user("m1", SIFRE, "customer")
    a = Business(owner=sahip, name="Matbaa A", slug="matbaa-a", tone="formal")
    b = Business(owner=baska_sahip, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    db.session.add_all([
        Order(business_id=a.id, customer_id=musteri.id, reference_code="PL-0007",
              status="shipped"),
        Order(business_id=b.id, customer_id=musteri.id, reference_code="PL-0099",
              status="shipped"),
    ])
    db.session.commit()
    return {"a": a, "b": b, "m1": musteri}


def _sor(app, veri, model, mesaj="Siparişim PL-0007 nerede?", konusma_id=None):
    app.extensions["llm"] = model
    konusma = conversations.add_user_message(
        business_id=veri["a"].id, customer_id=veri["m1"].id, text=mesaj,
        conversation_id=konusma_id)
    sonuc = loop.run_agent(veri["a"], veri["m1"], konusma, mesaj)
    db.session.commit()
    return sonuc, konusma


def _adimlar(konusma):
    return [(m.role, m.tool_name) for m in
            db.session.query(Message).filter_by(conversation_id=konusma.id).order_by(Message.id)]


def test_arac_gerektirmeyen_soru_dogrudan_cevaplanir(app, veri):
    model = SahteModel(_cevap("Merhaba, size nasıl yardımcı olabilirim?"))
    (cevap, araclar), konusma = _sor(app, veri, model, "Merhaba")
    assert (cevap, araclar) == ("Merhaba, size nasıl yardımcı olabilirim?", [])
    assert _adimlar(konusma) == [("user", None), ("assistant", None)]
    istek = model.istekler[0]
    assert istek["system"] == prompt.build_system_prompt(veri["a"])
    assert istek["messages"] == [llm.user_message("Merhaba")]
    assert istek["tools"] == ["get_order_status", "create_ticket", "estimate_price",
                             "search_knowledge"]


def test_arac_sonucu_modele_verilir_ve_adimlar_kaydedilir(app, veri):
    model = SahteModel(
        _cevap("", [("get_order_status", {"reference_code": "PL-0007",
                                          "business_id": veri["b"].id})]),
        _cevap("Siparişiniz kargoda."))
    (cevap, araclar), konusma = _sor(app, veri, model)
    assert (cevap, araclar) == ("Siparişiniz kargoda.", ["get_order_status"])
    assert _adimlar(konusma) == [("user", None), ("assistant", "get_order_status"),
                                 ("tool", "get_order_status"), ("assistant", None)]
    arac_adimi = db.session.query(Message).filter_by(role="tool").one()
    assert arac_adimi.tool_result["ok"] is True
    assert arac_adimi.tool_result["data"]["reference_code"] == "PL-0007"
    model_adimi = db.session.query(Message).filter_by(role="assistant").first()
    assert (model_adimi.input_tokens, model_adimi.output_tokens, model_adimi.duration_ms,
            model_adimi.prompt_version) == (100, 10, 5, prompt.PROMPT_VERSION)
    # İkinci istekte modelin kendi mesajı ve araç sonucu var.
    ikinci = model.istekler[1]["messages"]
    assert [m["role"] for m in ikinci] == ["user", "assistant", "tool"]
    assert '"ok":true' in ikinci[2]["content"]


def test_iki_arac_gerektiren_soru_tek_konusmada_cozulur(app, veri):
    """SD-05/D kabulü: sipariş ve SSS gerçek araçlarla tek konuşmada."""
    db.session.add_all([
        KnowledgeEntry(business_id=veri["a"].id, title="Teslim süresi",
                       content="Siparişler onaydan sonra 3 iş günü içinde kargoya verilir."),
        KnowledgeEntry(business_id=veri["a"].id, title="Ödeme yöntemleri",
                       content="Kredi kartı ve havale kabul edilir."),
        KnowledgeEntry(business_id=veri["b"].id, title="Teslim süresi",
                       content="B işletmesinde teslim 10 gündür."),
    ])
    db.session.commit()
    model = SahteModel(
        _cevap("", [("get_order_status", {"reference_code": "PL-0007"})]),
        _cevap("", [("search_knowledge", {"query": "Teslim süresi ne kadar?"})]),
        _cevap("Siparişiniz kargoda; teslim süremiz 3 iş günüdür."))
    (cevap, araclar), konusma = _sor(app, veri, model,
                                     "PL-0007 nerede ve teslim süreniz ne kadar?")
    assert araclar == ["get_order_status", "search_knowledge"]
    assert "3 iş günü" in cevap
    sonuclar = [m.tool_result for m in db.session.query(Message).filter_by(role="tool")
                .order_by(Message.id)]
    assert sonuclar[0]["data"]["status_label"] == "Kargoda"
    bilgi = sonuclar[1]["data"]["results"]
    assert bilgi[0]["title"] == "Teslim süresi" and "3 iş günü" in bilgi[0]["content"]
    assert all("10 gün" not in r["content"] for r in bilgi)  # B'nin kaydı gelmez
    assert model.istekler[0]["tools"] == ["get_order_status", "create_ticket",
                                          "estimate_price", "search_knowledge"]


def test_ayni_turda_iki_arac_istegi(app, veri):
    model = SahteModel(
        _cevap("Bakıyorum.", [("get_order_status", {"reference_code": "PL-0007"}),
                              ("create_ticket", {"subject": "Gecikme", "summary": "x"})]),
        _cevap("Siparişiniz kargoda, kaydınız açıldı."))
    (_, araclar), konusma = _sor(app, veri, model)
    assert araclar == ["get_order_status", "create_ticket"]
    assert _adimlar(konusma)[1:5] == [("assistant", "get_order_status"),
                                      ("assistant", "create_ticket"),
                                      ("tool", "get_order_status"), ("tool", "create_ticket")]
    assert db.session.query(Ticket).one().conversation_id == konusma.id


class HepAracIsteyenModel(SahteModel):
    """Her turda farklı argümanla araç ister: tekrar kuralı değil tur sınırı devreye girsin."""

    def __init__(self):
        super().__init__(None)

    def complete(self, **kw):
        super().complete(**kw)
        return _cevap("", [("get_order_status", {"reference_code": "PL-0007",
                                                 "tur": len(self.istekler)})])


def test_sonsuz_dongu_bes_turda_biter(app, veri, monkeypatch, caplog):
    # Ek "tur" alanı şemada yok, atılır; araç her seferinde başarılı döner.
    sema = dict(registry.REGISTRY["get_order_status"].input_schema)
    sema["properties"] = {**sema["properties"], "tur": {"type": "integer"}}
    defter = dict(registry.REGISTRY)
    defter["get_order_status"] = registry.Tool(
        "get_order_status", "", sema, registry.REGISTRY["get_order_status"].run)
    monkeypatch.setattr(registry, "REGISTRY", defter)
    model = HepAracIsteyenModel()
    with caplog.at_level(logging.WARNING):
        (cevap, _), konusma = _sor(app, veri, model)
    assert len(model.istekler) == 5
    assert "çözemedim" in cevap and "destek kaydı" in cevap
    assert "tur_siniri" in caplog.text
    assert [r for r, _ in _adimlar(konusma)].count("tool") == 5
    assert _adimlar(konusma)[-1] == ("assistant", None)


def test_ayni_arac_ayni_argumanla_tekrar_edilirse_durur(app, veri, caplog):
    istek = _cevap("", [("get_order_status", {"reference_code": "PL-0007"})])
    model = SahteModel(istek)
    with caplog.at_level(logging.WARNING):
        (cevap, _), _k = _sor(app, veri, model)
    assert len(model.istekler) == 2
    assert "çözemedim" in cevap
    assert "tekrar_eden_arac" in caplog.text
    assert db.session.query(Message).filter_by(role="tool").count() == 1


def test_arac_hatasi_bir_kez_modele_doner(app, veri):
    model = SahteModel(
        _cevap("", [("get_order_status", {"reference_code": "YOK-1"})]),
        _cevap("Bu kodla sipariş bulamadım, kodu kontrol eder misiniz?"))
    (cevap, _), _k = _sor(app, veri, model)
    assert cevap.startswith("Bu kodla sipariş bulamadım")
    hata = model.istekler[1]["messages"][-1]
    assert hata["role"] == "tool" and '"ok":false' in hata["content"]


def test_ikinci_arac_hatasinda_guvenli_mesajla_biter(app, veri, caplog):
    model = SahteModel(
        _cevap("", [("get_order_status", {"reference_code": "YOK-1"})]),
        _cevap("", [("get_order_status", {"reference_code": "YOK-2"})]),
        _cevap("Uydurma cevap"))
    with caplog.at_level(logging.WARNING):
        (cevap, _), _k = _sor(app, veri, model)
    assert len(model.istekler) == 2
    assert cevap.startswith("Bu isteği şu an tamamlayamadım.") and "destek kaydı" in cevap
    assert "arac_hatasi" in caplog.text


def test_bilet_araci_kapaliysa_iletisim_onerilir(app, veri):
    veri["a"].enabled_tools = ["get_order_status"]
    model = SahteModel(_cevap("", [("get_order_status", {"reference_code": "PL-0007"})]))
    (cevap, _), _k = _sor(app, veri, model)
    assert "destek kaydı" not in cevap and "işletmeyle doğrudan iletişime" in cevap
    assert model.istekler[0]["tools"] == ["get_order_status"]


def test_kapali_araci_model_isterse_calismaz(app, veri):
    veri["a"].enabled_tools = ["create_ticket"]
    model = SahteModel(_cevap("", [("get_order_status", {"reference_code": "PL-0007"})]),
                       _cevap("Sipariş takibi yapamıyorum."))
    (cevap, _), _k = _sor(app, veri, model)
    sonuc = db.session.query(Message).filter_by(role="tool").one().tool_result
    assert sonuc["ok"] is False and "kullanılamıyor" in sonuc["message"]
    assert cevap == "Sipariş takibi yapamıyorum."


def test_sure_butcesi_asilirsa_kesilir(app, veri, monkeypatch):
    zaman = iter([0, 0, 100, 100, 100])
    monkeypatch.setattr(loop.time, "monotonic", lambda: next(zaman))
    model = SahteModel(_cevap("", [("get_order_status", {"reference_code": "PL-0007"})]),
                       _cevap("geç cevap"))
    (cevap, _), _k = _sor(app, veri, model)
    assert len(model.istekler) == 1
    assert "uzun sürdü" in cevap


def test_bos_model_cevabi_uydurulmaz(app, veri):
    (cevap, _), _k = _sor(app, veri, SahteModel(_cevap("   ")))
    assert cevap.startswith("Bu soruya şu an cevap veremiyorum.")


def test_model_hatasi_yukari_iletilir(app, veri):
    with pytest.raises(llm.LLMQuotaError):
        _sor(app, veri, SahteModel(llm.LLMQuotaError("kota")))


def test_onceki_turlar_yalnizca_soru_ve_cevap_olarak_gider(app, veri):
    ilk = SahteModel(_cevap("", [("get_order_status", {"reference_code": "PL-0007"})]),
                     _cevap("Siparişiniz kargoda."))
    _sonuc, konusma = _sor(app, veri, ilk)
    ikinci = SahteModel(_cevap("Rica ederim."))
    _sor(app, veri, ikinci, "Teşekkürler", konusma_id=konusma.id)
    assert ikinci.istekler[0]["messages"] == [
        llm.user_message("Siparişim PL-0007 nerede?"),
        {"role": "assistant", "content": "Siparişiniz kargoda."},
        llm.user_message("Teşekkürler"),
    ]


# --- Sohbet API'siyle uçtan uca ---------------------------------------------

def test_sohbet_api_gercek_dongu_ile_calisir(app, veri):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    app.extensions["llm"] = SahteModel(
        _cevap("", [("get_order_status", {"reference_code": "PL-0007"})]),
        _cevap("Siparişiniz kargoda."))
    client = app.test_client()
    assert client.post("/login", data={"username": "m1", "password": SIFRE}).status_code == 302
    cevap = client.post("/api/b/matbaa-a/chat", json={"message": "PL-0007 nerede?"})
    assert cevap.status_code == 200
    assert cevap.get_json()["data"]["answer"] == "Siparişiniz kargoda."
    assert cevap.get_json()["data"]["tools_used"] == ["get_order_status"]
    konusma = db.session.query(Conversation).one()
    assert [r for r, _ in _adimlar(konusma)] == ["user", "assistant", "tool", "assistant"]


def test_sohbet_api_anahtar_yoksa_503(app, veri):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    client = app.test_client()
    client.post("/login", data={"username": "m1", "password": SIFRE})
    cevap = client.post("/api/b/matbaa-a/chat", json={"message": "merhaba"})
    assert cevap.status_code == 503
    assert cevap.get_json()["error"]["message"] == llm.LLMError.user_message
    assert [m.role for m in db.session.query(Message)] == ["user"]
