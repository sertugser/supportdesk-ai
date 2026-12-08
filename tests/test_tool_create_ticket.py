"""create_ticket araci testleri (SD-06/B)."""
import pytest

from app.agent.tools import create_ticket
from app.extensions import db
from app.models import Business, Conversation, Ticket, User


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    a = Business(owner=_kullanici("sahip_a", "owner"), name="A", slug="isletme-a")
    b = Business(owner=_kullanici("sahip_b", "owner"), name="B", slug="isletme-b")
    m1 = _kullanici("m1", "customer")
    m2 = _kullanici("m2", "customer")
    db.session.add_all([a, b])
    db.session.commit()
    k_a_m1 = Conversation(business_id=a.id, customer_id=m1.id)
    k_a_m2 = Conversation(business_id=a.id, customer_id=m2.id)
    k_b_m1 = Conversation(business_id=b.id, customer_id=m1.id)
    db.session.add_all([k_a_m1, k_a_m2, k_b_m1])
    db.session.commit()
    return {"a": a, "b": b, "m1": m1, "m2": m2,
            "k_a_m1": k_a_m1, "k_a_m2": k_a_m2, "k_b_m1": k_b_m1}


_VARSAYILAN = {"subject": "Toplu sipariş indirimi", "summary": "500 adet için fiyat istiyor"}


def _calistir(veri, args=_VARSAYILAN, isletme="a", musteri="m1", konusma="k_a_m1"):
    return create_ticket.run(args, business_id=veri[isletme].id,
                             customer_id=veri[musteri].id,
                             conversation_id=veri[konusma].id)


def test_kayit_dogru_isletme_ve_musteriyle_olusur(veri):
    sonuc = _calistir(veri)
    assert sonuc["ok"] is True
    assert sonuc["data"] == {"reference_code": "DK-0001", "created": True,
                             "status": "open", "priority": "normal"}
    assert "referans no: DK-0001" in sonuc["message"]

    kayit = db.session.query(Ticket).one()
    assert kayit.business_id == veri["a"].id
    assert kayit.customer_id == veri["m1"].id
    assert kayit.conversation_id == veri["k_a_m1"].id
    assert kayit.subject == "Toplu sipariş indirimi"
    assert kayit.summary == "500 adet için fiyat istiyor"


def test_ayni_konusmada_ikinci_istek_mevcut_kaydi_gunceller(veri):
    _calistir(veri)
    sonuc = _calistir(veri, {"subject": "Toplu sipariş", "summary": "Adet 800 oldu"})
    assert sonuc["ok"] is True
    assert sonuc["data"]["created"] is False
    assert sonuc["data"]["reference_code"] == "DK-0001"
    assert "güncellendi" in sonuc["message"]
    kayit = db.session.query(Ticket).one()
    assert kayit.summary == "Adet 800 oldu"


def test_modelin_verdigi_kimlikler_yoksayilir(veri):
    sonuc = _calistir(veri, {"subject": "x", "summary": "y",
                             "business_id": veri["b"].id, "customer_id": veri["m2"].id,
                             "conversation_id": veri["k_a_m2"].id, "priority": "low"})
    assert sonuc["ok"] is True
    kayit = db.session.query(Ticket).one()
    assert (kayit.business_id, kayit.customer_id, kayit.conversation_id) == (
        veri["a"].id, veri["m1"].id, veri["k_a_m1"].id)
    assert kayit.priority == "normal"


@pytest.mark.parametrize("konusma,musteri,isletme", [
    ("k_a_m2", "m1", "a"),  # ayni isletmede baska musterinin konusmasi
    ("k_b_m1", "m1", "a"),  # baska isletmenin konusmasi
])
def test_eslesmeyen_konusmaya_kayit_acilmaz(veri, konusma, musteri, isletme):
    sonuc = _calistir(veri, isletme=isletme, musteri=musteri, konusma=konusma)
    assert sonuc == {"ok": False, "data": None, "message": create_ticket._ACILAMADI}
    assert db.session.query(Ticket).count() == 0


@pytest.mark.parametrize("args", [{}, {"subject": ""}, {"subject": "  ", "summary": "x"},
                                  {"subject": 5}, None, "kayit ac"])
def test_konu_yoksa_sorun_sorulur(veri, args):
    sonuc = _calistir(veri, args)
    assert sonuc == {"ok": False, "data": None, "message": create_ticket._KONU_YOK}
    assert db.session.query(Ticket).count() == 0


def test_ozet_eksikse_bos_kaydedilir(veri):
    sonuc = _calistir(veri, {"subject": "Bilgi istiyor"})
    assert sonuc["ok"] is True
    assert db.session.query(Ticket).one().summary == ""


def test_uzun_metinler_kirpilir(veri):
    _calistir(veri, {"subject": "k" * 500, "summary": "o" * 5000})
    kayit = db.session.query(Ticket).one()
    assert len(kayit.subject) == 200
    assert len(kayit.summary) == 2000


@pytest.mark.parametrize("konu,ozet,beklenen", [
    ("ACİL: baskı yanlış çıktı", "", "high"),
    ("Hasarlı ürün", "kutu ezik geldi", "high"),
    ("İADE talebi", "", "high"),
    ("Soru", "Para iadesi ne zaman yatar?", "high"),
    ("ŞIKAYET", "", "normal"),  # 'şıkayet' yazimi kurala uymaz
    ("Fatura adresi değişikliği", "Yeni adres verdi", "normal"),
])
def test_oncelik_basit_kurala_gore(konu, ozet, beklenen):
    assert create_ticket.priority_for(konu, ozet) == beklenen


def test_yuksek_oncelik_kayda_yazilir(veri):
    sonuc = _calistir(veri, {"subject": "Kırık ürün", "summary": "Kupa kırık geldi"})
    assert sonuc["data"]["priority"] == "high"
    assert db.session.query(Ticket).one().priority == "high"


def test_sema_kimlik_ve_oncelik_alanlarini_icermez():
    assert set(create_ticket.INPUT_SCHEMA["properties"]) == {"subject", "summary"}
    assert create_ticket.INPUT_SCHEMA["additionalProperties"] is False
    assert create_ticket.NAME == "create_ticket"
