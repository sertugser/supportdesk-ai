"""İşletme paneli: bilgi ve SSS yönetimi (SD-10/A)."""
import pytest
from flask import g

from app.agent.tools import search_knowledge
from app.extensions import db
from app.models import Business, KnowledgeEntry
from app.services import knowledge
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    create_user("musteri", SIFRE, "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    b_kaydi = knowledge.create_entry(business_id=b.id, title="B iade", content="B'nin iade kuralı 30 gün.")
    return {"a": a.id, "b": b.id, "b_kaydi": b_kaydi.id}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _ekle(client, title="Teslim süresi", content="Siparişler 3-5 iş gününde hazırlanır."):
    return client.post("/owner/knowledge/new", data={"title": title, "content": content})


def test_giris_ve_sahip_rolu_gerekir(app, veri):
    assert app.test_client().get("/owner/knowledge").status_code == 302
    assert _giris(app, "musteri").get("/owner/knowledge").status_code == 403


def test_ekle_listele(app, veri):
    client = _giris(app)
    assert _ekle(client).status_code == 302
    html = client.get("/owner/knowledge").get_data(as_text=True)
    assert "Teslim süresi" in html and "3-5 iş gününde" in html
    assert "B iade" not in html  # başka işletmenin kaydı listede yok


def test_yeni_bilgi_hemen_aramada_bulunur(app, veri):
    """SD-10/A kabulü: panelden eklenen bilgi search_knowledge ile hemen bulunur."""
    client = _giris(app)
    assert search_knowledge.run({"query": "Kargo kaç günde gelir?"},
                                business_id=veri["a"])["data"]["found"] is False
    _ekle(client, "Kargo süresi", "Kargo 1-3 iş gününde teslim edilir.")
    sonuc = search_knowledge.run({"query": "Kargo kaç günde gelir?"}, business_id=veri["a"])
    assert sonuc["data"]["found"]
    assert sonuc["data"]["results"][0]["title"] == "Kargo süresi"


def test_onizleme_ajanin_bulacagini_gosterir(app, veri):
    client = _giris(app)
    _ekle(client)
    html = client.get("/owner/knowledge?q=Teslim süresi ne kadar?").get_data(as_text=True)
    assert "Asistanın göreceği kayıtlar" in html and "<strong>Teslim süresi</strong>" in html
    html = client.get("/owner/knowledge?q=Uzaya roket gönderiyor musunuz?").get_data(as_text=True)
    assert "kayıt bulunamadı" in html


def test_onizleme_baska_isletmenin_kaydini_bulmaz(app, veri):
    html = _giris(app).get("/owner/knowledge?q=iade kuralı").get_data(as_text=True)
    assert "B iade" not in html and "kayıt bulunamadı" in html


def test_duzenle(app, veri):
    client = _giris(app)
    _ekle(client)
    kayit = db.session.query(KnowledgeEntry).filter_by(business_id=veri["a"]).one()
    form = client.get(f"/owner/knowledge/{kayit.id}/edit").get_data(as_text=True)
    assert "3-5 iş gününde" in form
    client.post(f"/owner/knowledge/{kayit.id}/edit", data={"title": "Teslim", "content": "Yeni süre 2 gün."})
    db.session.refresh(kayit)
    assert (kayit.title, kayit.content) == ("Teslim", "Yeni süre 2 gün.")


def test_sil(app, veri):
    client = _giris(app)
    _ekle(client)
    kayit_id = db.session.query(KnowledgeEntry.id).filter_by(business_id=veri["a"]).scalar()
    assert client.post(f"/owner/knowledge/{kayit_id}/delete").status_code == 302
    assert db.session.get(KnowledgeEntry, kayit_id) is None


@pytest.mark.parametrize("islem", ["edit_get", "edit_post", "delete"])
def test_baska_isletmenin_kaydi_404(app, veri, islem):
    client = _giris(app)
    adres = f"/owner/knowledge/{veri['b_kaydi']}"
    if islem == "edit_get":
        cevap = client.get(adres + "/edit")
    elif islem == "edit_post":
        cevap = client.post(adres + "/edit", data={"title": "ele geçirildi", "content": "x"})
    else:
        cevap = client.post(adres + "/delete")
    assert cevap.status_code == 404
    kayit = db.session.get(KnowledgeEntry, veri["b_kaydi"])
    assert kayit is not None and kayit.title == "B iade"


@pytest.mark.parametrize("title,content", [
    ("", "içerik"), ("Başlık", ""), ("Başlık", "   "),
    ("x" * 201, "içerik"), ("Başlık", "x" * 2001),
])
def test_bos_ve_uzun_girdi_reddedilir(app, veri, title, content):
    cevap = _ekle(_giris(app), title, content)
    assert cevap.status_code == 200 and "is-invalid" in cevap.get_data(as_text=True)
    assert db.session.query(KnowledgeEntry).filter_by(business_id=veri["a"]).count() == 0


def test_servis_bos_icerigi_reddeder(veri):
    with pytest.raises(ValueError):
        knowledge.create_entry(business_id=veri["a"], title="Başlık", content="  ")
    assert knowledge.update_entry(business_id=veri["a"], entry_id=veri["b_kaydi"],
                                  title="x", content="y") is None
    assert knowledge.delete_entry(business_id=veri["a"], entry_id=veri["b_kaydi"]) is False


def test_icerik_kacislanir(app, veri):
    client = _giris(app)
    _ekle(client, "<b>kalın</b>", "<script>alert(1)</script>")
    html = client.get("/owner/knowledge").get_data(as_text=True)
    assert "<script>alert(1)" not in html and "<b>kalın</b>" not in html


def test_menude_bilgi_baglantisi(app, veri):
    assert 'href="/owner/knowledge"' in _giris(app).get("/owner/products").get_data(as_text=True)
