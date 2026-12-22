"""İşletme paneli: konuşma geçmişi ve ajan adımları (SD-11/B)."""
import re

import pytest
from flask import g

from app.agent import loop
from app.extensions import db
from app.models import Business, Conversation, Message, Order
from app.services import agent_log, conversations
from app.services.accounts import create_user
from app.agent import llm
from tests.sahte_llm import SahteModel

SIFRE = "Parola123!"


def cevap(text="", calls=(), input_tokens=0, output_tokens=0, duration_ms=0):
    cagrilar = [llm.ToolCall(f"c{i}", ad, args) for i, (ad, args) in enumerate(calls)]
    mesaj = {"role": "assistant", "content": text, "tool_calls": cagrilar,
             "provider": "sahte", "raw": {"text": text}}
    return llm.LLMResponse(text, cagrilar, mesaj, input_tokens, output_tokens, duration_ms,
                           "sahte-model")


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    musteri = create_user("ayse", SIFRE, "customer")
    a = Business(owner_id=sahip_a.id, name="A", slug="isletme-a")
    b = Business(owner_id=sahip_b.id, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    db.session.add(Order(business_id=a.id, customer_id=musteri.id, reference_code="PL-0007",
                         status="shipped"))
    db.session.commit()

    # Gerçek ajan döngüsüyle iki turlu bir konuşma (sahte model).
    app.extensions["llm"] = SahteModel(
        cevap(calls=[("get_order_status", {"reference_code": "PL-0007"})], input_tokens=120,
              output_tokens=8, duration_ms=900),
        cevap("Siparişiniz kargoda.", input_tokens=150, output_tokens=12, duration_ms=1100),
        cevap("Rica ederim.", input_tokens=90, output_tokens=4, duration_ms=500))
    k = None
    for soru in ("PL-0007 nerede?", "Teşekkürler"):
        k = conversations.add_user_message(business_id=a.id, customer_id=musteri.id, text=soru,
                                           conversation_id=k.id if k else None)
        loop.run_agent(a, musteri, k, soru)
        db.session.commit()
    kb = Conversation(business_id=b.id, customer_id=musteri.id, title="B'nin gizli konuşması")
    kb.messages.append(Message(business_id=b.id, role="user", content="B gizli soru"))
    db.session.add(kb)
    db.session.commit()
    return {"a": a.id, "b": b.id, "k_a": k.id, "k_b": kb.id}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def test_turlar_adim_adim(veri):
    [ilk, ikinci] = agent_log.conversation_turns(business_id=veri["a"], conversation_id=veri["k_a"])
    assert ilk.soru.content == "PL-0007 nerede?"
    assert [a["tur"] for a in ilk.adimlar] == ["arac", "sonuc"]
    arac, sonuc = ilk.adimlar
    assert (arac["kod"], arac["ad"], arac["argumanlar"]) == (
        "get_order_status", "Sipariş durumu", {"reference_code": "PL-0007"})
    assert sonuc["basarili"] is True and "PL-0007" in sonuc["ozet"]
    assert ilk.cevap.content == "Siparişiniz kargoda."
    assert (ilk.giris_token, ilk.cikis_token, ilk.sure_ms >= 2000) == (270, 20, True)
    assert (ikinci.soru.content, ikinci.adimlar, ikinci.cevap.content) == (
        "Teşekkürler", [], "Rica ederim.")


def test_arac_sonucunun_verisi_gosterilmez(veri):
    [ilk, _] = agent_log.conversation_turns(business_id=veri["a"], conversation_id=veri["k_a"])
    assert set(ilk.adimlar[1]) == {"tur", "ad", "basarili", "ozet", "sure_ms"}


def test_duzeltilen_cevap_ayri_gosterilir(app, veri):
    k = db.session.get(Conversation, veri["k_a"])
    for rol, metin in (("user", "Paramı iade edin."), ("assistant", "Kaydınız açıldı."),
                       ("assistant", "İsterseniz destek kaydı açabilirim.")):
        db.session.add(Message(business_id=k.business_id, conversation_id=k.id, role=rol,
                               content=metin))
    db.session.commit()
    son = agent_log.conversation_turns(business_id=veri["a"], conversation_id=k.id)[-1]
    assert son.adimlar == [{"tur": "duzeltilen", "ozet": "Kaydınız açıldı."}]
    assert son.cevap.content == "İsterseniz destek kaydı açabilirim."
    html = _giris(app).get(f"/owner/conversations/{k.id}").get_data(as_text=True)
    assert re.search(r'class="arac-satiri arac-duzeltilen">\s*<span class="arac-etiket">'
                     r'Düzeltilen cevap</span>\s*<span class="arac-not">müşteriye gönderilmedi</span>'
                     r'\s*<s class="arac-sonuc">Kaydınız açıldı.</s>', html)


def test_liste_ozeti(veri):
    [satir] = agent_log.list_conversations(business_id=veri["a"])
    assert satir["konusma"].id == veri["k_a"]
    assert (satir["soru_sayisi"], satir["token"], satir["araclar"], satir["kayit"]) == (
        2, 384, ["Sipariş durumu"], False)


def test_baska_isletmenin_konusmasi_gorunmez(veri):
    assert agent_log.conversation_turns(business_id=veri["a"], conversation_id=veri["k_b"]) == []
    assert agent_log.get_conversation(business_id=veri["a"], conversation_id=veri["k_b"]) is None


def test_panel_sayfalari(app, veri):
    client = _giris(app)
    liste = client.get("/owner/conversations").get_data(as_text=True)
    assert "PL-0007 nerede?" in liste and "Sipariş durumu" in liste
    assert "B&#39;nin gizli konuşması" not in liste and "gizli" not in liste
    detay = client.get(f"/owner/conversations/{veri['k_a']}").get_data(as_text=True)
    for parca in ("Tur 1", "Tur 2", "Araç çağrısı", "get_order_status", "reference_code=PL-0007",
                  "Sonuç: başarılı", "Siparişiniz kargoda.", "270 giriş / 20 çıkış token"):
        assert parca in detay
    # Müşteri sohbetindeki araç satırı dili: Bootstrap rozetleri yok; balonlar esnek sütunda.
    assert "text-bg-primary" not in detay and "text-bg-success" not in detay
    assert re.search(r'<li class="arac-satiri">\s*<span class="arac-etiket">Araç çağrısı</span>\s*'
                     r'<span class="arac-baslik">Sipariş durumu</span>\s*'
                     r'<code class="arac-adi">get_order_status</code>\s*'
                     r'<span class="arac-arg">reference_code=PL-0007</span>', detay)
    assert re.search(r'<li class="arac-satiri">\s*<span class="arac-etiket">Sonuç: başarılı</span>'
                     r'\s*<span class="arac-sonuc">[^<]*PL-0007[^<]*</span>\s*'
                     r'<span class="arac-sure">\d+ ms</span>', detay)
    assert detay.count('class="card-body konusma-turu"') == 2
    sira = [detay.index(parca) for parca in ('mesaj mesaj-musteri">PL-0007 nerede?',
                                             'class="arac-adimlari',
                                             'mesaj mesaj-asistan">Siparişiniz kargoda.')]
    assert sira == sorted(sira)
    assert client.get(f"/owner/conversations/{veri['k_b']}").status_code == 404
    assert client.get("/owner/conversations/99999999999").status_code == 404
    assert 'href="/owner/conversations"' in liste


@pytest.mark.parametrize("kim, beklenen", [(None, 302), ("ayse", 403)])
def test_yetkisiz_erisim(app, veri, kim, beklenen):
    client = _giris(app, kim) if kim else app.test_client()
    assert client.get("/owner/conversations").status_code == beklenen
    assert client.get(f"/owner/conversations/{veri['k_a']}").status_code == beklenen


def test_bos_liste(app, veri):
    html = _giris(app, "sahip_b").get("/owner/conversations").get_data(as_text=True)
    assert "B&#39;nin gizli konuşması" in html or "B'nin gizli konuşması" in html


def test_ic_ice_arguman_okunur_yazilir(app, veri):
    k = db.session.get(Conversation, veri["k_a"])
    for alanlar in ({"role": "user", "content": "500 gram kaça?"},
                    {"role": "assistant", "tool_name": "estimate_price",
                     "tool_args": {"rule": "PLA baskı", "values": {"gram": 500}}},
                    {"role": "tool", "tool_name": "estimate_price", "duration_ms": 1500,
                     "tool_result": {"ok": False, "message": "Kural bulunamadı."}}):
        db.session.add(Message(business_id=k.business_id, conversation_id=k.id, **alanlar))
    db.session.commit()
    son = agent_log.conversation_turns(business_id=veri["a"], conversation_id=k.id)[-1]
    assert son.adimlar[0]["arguman_metni"] == 'rule=PLA baskı, values={"gram": 500}'
    html = _giris(app).get(f"/owner/conversations/{k.id}").get_data(as_text=True)
    assert "values={&#34;gram&#34;: 500}" in html and "Fiyat hesaplama" in html
    assert re.search(r'<li class="arac-satiri arac-hata">\s*<span class="arac-etiket">Sonuç: hata</span>'
                     r'\s*<span class="arac-sonuc">Kural bulunamadı.</span>\s*'
                     r'<span class="arac-sure">1,5 sn</span>', html)
