"""Rapor: cevaplanamayan ve yönlendirilen sorular (SD-11/D)."""
from datetime import timedelta

import pytest
from flask import g

from app.agent import llm, loop
from app.extensions import db
from app.models import Business, KnowledgeEntry, Message
from app.models.base import utcnow
from app.services import conversations, reports
from app.services.accounts import create_user
from tests.sahte_llm import SahteModel

SIFRE = "Parola123!"


def _cevap(text="", calls=()):
    cagrilar = [llm.ToolCall(f"c{i}", ad, args) for i, (ad, args) in enumerate(calls)]
    mesaj = {"role": "assistant", "content": text, "tool_calls": cagrilar, "provider": "sahte",
             "raw": {"text": text}}
    return llm.LLMResponse(text, cagrilar, mesaj, 10, 5, 100, "sahte")


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    musteri = create_user("ayse", SIFRE, "customer")
    a = Business(owner_id=sahip.id, name="A", slug="isletme-a")
    b = Business(owner_id=sahip_b.id, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    db.session.add(KnowledgeEntry(business_id=a.id, title="Teslim süresi",
                                  content="3 iş günü."))
    db.session.commit()

    def sor(isletme, soru, *cevaplar):
        """Gerçek ajan döngüsüyle bir tur (sahte model)."""
        app.extensions["llm"] = SahteModel(*cevaplar)
        k = conversations.add_user_message(business_id=isletme.id, customer_id=musteri.id,
                                           text=soru)
        loop.run_agent(isletme, musteri, k, soru)
        db.session.commit()
        return k.id

    sor(a, "Teslim süresi ne kadar?",
        _cevap(calls=[("search_knowledge", {"query": "teslim süresi"})]),
        _cevap("Teslim 3 iş günüdür."))
    sor(a, "Toptan alımda vade farkı var mı?",
        _cevap(calls=[("search_knowledge", {"query": "toptan vade farkı"})]),
        _cevap("Bu konuda size net bilgi veremem."))
    sor(a, "Toptan alımda vade farkı uyguluyor musunuz?",
        _cevap("Bu konuda bilgim yok, işletmeye danışabilirsiniz."))
    sor(a, "Kupam kırık geldi, paramı iade edin.",
        _cevap(calls=[("create_ticket", {"subject": "Kırık kupa", "summary": "İade isteği"})]),
        _cevap("Destek kaydınız açıldı: DK-0001."))
    sor(a, "Yarın hava nasıl olacak?",
        _cevap("Hava durumu konusunda yardımcı olamıyorum; yalnızca siparişlerinizle ilgili "
               "sorulara cevap verebilirim."))
    sor(b, "B'nin gizli sorusu?", _cevap("Bu konuda bilgim yok."))
    return {"a": a.id, "b": b.id}


def _neden_haritasi(satirlar):
    return {s["soru"]: s["neden"] for s in satirlar}


def test_siniflandirma(veri):
    satirlar = reports.unanswered(business_id=veri["a"])
    assert _neden_haritasi(satirlar) == {
        "Toptan alımda vade farkı var mı?": "bilgi_yok",
        "Toptan alımda vade farkı uyguluyor musunuz?": "bilgi_yok",
        "Kupam kırık geldi, paramı iade edin.": "destek_kaydi",
        "Yarın hava nasıl olacak?": "kapsam_disi",
    }
    assert "Teslim süresi ne kadar?" not in _neden_haritasi(satirlar)


@pytest.mark.parametrize("cevap, neden", [
    ("Ben yalnızca PrintLab 3D ürünleri hakkında yardımcı olabilirim, bu yüzden hava durumu "
     "hakkında bilgi veremiyorum.", "kapsam_disi"),
    ("Bu konuda elimde net bir bilgi bulunmuyor maalesef.", "bilgi_yok"),
    ("Siparişiniz kargoda.", None),
])
def test_cevap_metninden_neden(cevap, neden):
    assert reports._neden(cevap, [], loop.GUVENLI_MESAJLAR) == neden


def test_dongu_hatasi_raporda(app, veri):
    a = db.session.get(Business, veri["a"])
    k = conversations.add_user_message(business_id=a.id, customer_id=a.owner_id + 2,
                                       text="Fiyat ne?")
    db.session.add(Message(business_id=a.id, conversation_id=k.id, role="assistant",
                           content=loop.GUVENLI_MESAJLAR[0] + " İsterseniz kayıt açabilirim."))
    db.session.commit()
    assert _neden_haritasi(reports.unanswered(business_id=a.id))["Fiyat ne?"] == "hata"


def test_model_hatasinda_cevapsiz_kalan_soru(app, veri):
    a = db.session.get(Business, veri["a"])
    with pytest.raises(llm.LLMError):
        app.extensions["llm"] = SahteModel(llm.LLMError("bağlantı koptu"))
        k = conversations.add_user_message(business_id=a.id, customer_id=a.owner_id + 2,
                                           text="PL-0007 nerede?")
        loop.run_agent(a, db.session.get(type(a.owner), a.owner_id + 2), k, "PL-0007 nerede?")
    db.session.rollback()
    assert "PL-0007 nerede?" not in _neden_haritasi(reports.unanswered(business_id=a.id))
    db.session.query(Message).filter_by(content="PL-0007 nerede?").update(
        {"created_at": utcnow() - timedelta(minutes=5)})
    db.session.commit()
    assert _neden_haritasi(reports.unanswered(business_id=a.id))["PL-0007 nerede?"] == "hata"


def test_benzer_sorular_gruplanir(veri):
    gruplar = reports.group_questions(reports.unanswered(business_id=veri["a"]))
    ilk = gruplar[0]
    assert ilk["sayi"] == 2 and ilk["nedenler"] == ["bilgi_yok"]
    assert {ilk["soru"], *ilk["ornekler"]} == {
        "Toptan alımda vade farkı var mı?", "Toptan alımda vade farkı uyguluyor musunuz?"}
    assert [g["sayi"] for g in gruplar] == [2, 1, 1]


def test_eski_sorular_rapora_girmez(veri):
    db.session.query(Message).filter_by(business_id=veri["a"]).update(
        {"created_at": utcnow() - timedelta(days=reports.RAPOR_GUN + 1)})
    db.session.commit()
    assert reports.unanswered(business_id=veri["a"]) == []


def test_panel_raporu(app, veri):
    client = app.test_client()
    client.post("/login", data={"username": "sahip_a", "password": SIFRE})
    html = client.get("/owner/conversations/unanswered").get_data(as_text=True)
    for parca in ("Toptan alımda vade farkı", "Bilgi yok", "Destek kaydına yönlendirildi",
                  "Kapsam dışı", "4 soru, 3 grup", "Bilgi ekle"):
        assert parca in html
    assert "gizli" not in html and "Teslim süresi ne kadar?" not in html
    assert "/owner/knowledge/new?title=Toptan" in html


def test_bilgi_ekle_kisayolu_basligi_doldurur(app, veri):
    client = app.test_client()
    client.post("/login", data={"username": "sahip_a", "password": SIFRE})
    html = client.get("/owner/knowledge/new?title=Vade+farkı+var+mı%3F").get_data(as_text=True)
    assert 'value="Vade farkı var mı?"' in html
    uzun = client.get("/owner/knowledge/new?title=" + "x" * 500).get_data(as_text=True)
    assert "x" * 200 in uzun and "x" * 201 not in uzun


def test_bos_rapor(app, veri):
    client = app.test_client()
    client.post("/login", data={"username": "sahip_b", "password": SIFRE})
    html = client.get("/owner/conversations/unanswered").get_data(as_text=True)
    assert "B&#39;nin gizli sorusu?" in html or "B'nin gizli sorusu?" in html
    assert "Toptan" not in html
