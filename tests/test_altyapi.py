"""Test altyapısı (SD-13/A): ağ koruması, şifre hash'i, ortak fixture'lar ve sahte modelle tam zincir."""
import socket

import pytest

from app.agent import llm
from app.extensions import db
from app.models import Message, User
from app.services import orders
from app.services.accounts import create_user
from tests.sahte_llm import cevap


def test_ag_kapali_disari_baglanti_hata_verir():
    with pytest.raises(RuntimeError, match="ağ erişimi kapalı"):
        socket.create_connection(("93.184.216.34", 443), timeout=1)


def test_yerel_baglanti_serbest():
    sunucu = socket.socket()
    sunucu.bind(("127.0.0.1", 0))
    sunucu.listen(1)
    try:
        socket.create_connection(sunucu.getsockname(), timeout=1).close()
    finally:
        sunucu.close()


def test_gercek_saglayici_istemcisi_testte_api_ye_ulasamaz(app):
    """Anahtar girilmiş olsa bile test gerçek API'ye istek atamaz; anlaşılır hata döner."""
    app.config.update(LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="sk-ant-test-yok",
                      LLM_MAX_RETRIES=0, LLM_TIMEOUT=2)
    istemci = llm.create_client(app.config)
    with pytest.raises(llm.LLMError):
        istemci.complete(system="test", messages=[llm.user_message("merhaba")], tools=())


def test_testlerde_hizli_sifre_hashi(app):
    kullanici = create_user("hizli", "Parola123!", "customer")
    assert kullanici.password_hash.startswith("pbkdf2:sha256:1000$")
    assert kullanici.check_password("Parola123!")


@pytest.mark.gercek_sifre
def test_uygulamanin_kendi_sifre_yontemi_scrypt(app):
    kullanici = create_user("gercek", "Parola123!", "customer")
    assert kullanici.password_hash.startswith("scrypt:")


def test_kullanicilar_ve_giris_fixturelari(kullanicilar, giris):
    assert kullanicilar["a"].owner.username == "sahip_a"
    assert db.session.query(User).count() == 4
    assert giris("ayse").get("/me/orders").status_code == 200
    assert giris("sahip_a").get("/owner/orders").status_code == 200


def test_sahte_modelle_tam_zincir_api_ajan_arac_servis(kullanicilar, giris, sahte_llm):
    """Gerçek API uç noktası, gerçek ajan döngüsü, gerçek araç ve servis; yalnızca model sahte."""
    a, ayse = kullanicilar["a"], kullanicilar["ayse"]
    siparis = orders.create_order(business_id=a.id, customer_id=ayse.id,
                                  items=[{"description": "Kupa", "quantity": 2, "unit_price_kurus": 5000}])
    model = sahte_llm(
        # Model başka işletmenin kimliğini de göndermeye çalışıyor: şema bunu atar.
        cevap(calls=[("get_order_status", {"reference_code": siparis.reference_code.lower(),
                                           "business_id": kullanicilar["b"].id})]),
        cevap("Siparişiniz hazırlanıyor."),
    )
    yanit = giris("ayse").post("/api/b/isletme-a/chat", json={"message": "Siparişim nerede?"})

    assert yanit.status_code == 200
    veri = yanit.get_json()["data"]
    assert veri["answer"] == "Siparişiniz hazırlanıyor."
    assert veri["tools_used"] == ["get_order_status"]
    assert len(model.istekler) == 2
    assert "get_order_status" in model.istekler[0]["tools"]

    adimlar = (db.session.query(Message).filter_by(conversation_id=veri["conversation_id"])
               .order_by(Message.id).all())
    assert [(m.role, m.tool_name) for m in adimlar] == [
        ("user", None), ("assistant", "get_order_status"), ("tool", "get_order_status"), ("assistant", None)]
    arac_sonucu = adimlar[2].tool_result
    assert arac_sonucu["ok"] and arac_sonucu["data"]["status"] == "preparing"
    assert arac_sonucu["data"]["total"] == "100,00 TL"


def test_sahte_model_hatasi_apide_anlasilir_503(kullanicilar, giris, sahte_llm):
    sahte_llm(llm.LLMNetworkError("bağlantı yok"))
    yanit = giris("ayse").post("/api/b/isletme-a/chat", json={"message": "Merhaba"})
    assert yanit.status_code == 503
    assert "kullanılamıyor" in yanit.get_json()["error"]["message"]
