"""İşletme paneli: destek kayıtları (SD-10/C)."""
import re

import pytest
from flask import g

from app.agent.tools import create_ticket
from app.extensions import db
from app.models import Business, Conversation, Message, Ticket
from app.services import tickets
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    musteri = create_user("ayse", SIFRE, "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()

    def konusma(isletme, *satirlar):
        k = Conversation(business_id=isletme.id, customer_id=musteri.id)
        for rol, metin, *arac in satirlar:
            k.messages.append(Message(role=rol, content=metin, tool_name=arac[0] if arac else None))
        db.session.add(k)
        db.session.commit()
        return k.id

    k_a = konusma(a, ("user", "Kupalar kırık geldi, biriyle görüşmek istiyorum."),
                  ("assistant", "", "create_ticket"),
                  ("assistant", "Destek kaydınız açıldı."))
    k_b = konusma(b, ("user", "B'deki gizli şikâyet"))

    def ac(isletme_id, konusma_id, konu, ozet):
        sonuc = create_ticket.run({"subject": konu, "summary": ozet}, business_id=isletme_id,
                                  customer_id=musteri.id, conversation_id=konusma_id)
        assert sonuc["ok"], sonuc
        return db.session.query(Ticket).filter_by(business_id=isletme_id,
                                                  conversation_id=konusma_id).one().id

    return {"a": a.id, "b": b.id,
            "kayit_a": ac(a.id, k_a, "Kırık kupa şikayeti", "Müşteri 3 kupanın kırık geldiğini söylüyor."),
            "kayit_b": ac(b.id, k_b, "B konusu", "B özeti")}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _rozet(html):
    eslesme = re.search(r'text-bg-danger ms-1" title="Açık kayıt">(\d+)<', html)
    return int(eslesme.group(1)) if eslesme else 0


def test_ajanin_actigi_kayit_panelde_gorunur_ve_kapatilir(app, veri):
    """SD-10/C kabulü."""
    client = _giris(app)
    liste = client.get("/owner/tickets").get_data(as_text=True)
    assert "Kırık kupa şikayeti" in liste and "DK-0001" in liste and "ayse" in liste
    assert "Yüksek" in liste  # "kırık" sözcüğü önceliği yükseltir

    detay = client.get(f"/owner/tickets/{veri['kayit_a']}").get_data(as_text=True)
    assert "3 kupanın kırık geldiğini" in detay
    assert "Kupalar kırık geldi, biriyle görüşmek istiyorum." in detay  # konuşma
    assert "create_ticket" not in detay

    cevap = client.post(f"/owner/tickets/{veri['kayit_a']}",
                        data={"status": "closed", "owner_note": "Yeni kupa kargoya verildi."})
    assert cevap.status_code == 302
    kayit = db.session.get(Ticket, veri["kayit_a"])
    assert (kayit.status, kayit.owner_note) == ("closed", "Yeni kupa kargoya verildi.")


def test_durum_filtresi(app, veri):
    client = _giris(app)
    client.post(f"/owner/tickets/{veri['kayit_a']}", data={"status": "in_progress", "owner_note": ""})
    assert "Kırık kupa" in client.get("/owner/tickets?status=in_progress").get_data(as_text=True)
    assert "Kırık kupa" not in client.get("/owner/tickets?status=open").get_data(as_text=True)
    assert "Kırık kupa" in client.get("/owner/tickets?status=gecersiz").get_data(as_text=True)


def test_menu_rozeti_acik_kayit_sayisi(app, veri):
    client = _giris(app)
    assert _rozet(client.get("/owner/products").get_data(as_text=True)) == 1
    client.post(f"/owner/tickets/{veri['kayit_a']}", data={"status": "closed", "owner_note": ""})
    assert _rozet(client.get("/owner/products").get_data(as_text=True)) == 0


def test_musteride_rozet_ve_menu_yok(app, veri):
    html = _giris(app, "ayse").get("/me").get_data(as_text=True)
    assert 'href="/owner/tickets"' not in html and _rozet(html) == 0


def test_liste_yalnizca_kendi_kayitlari(app, veri):
    html = _giris(app).get("/owner/tickets").get_data(as_text=True)
    assert "B konusu" not in html


@pytest.mark.parametrize("islem", ["detay", "guncelle"])
def test_baska_isletmenin_kaydi_404(app, veri, islem):
    client = _giris(app)
    adres = f"/owner/tickets/{veri['kayit_b']}"
    cevap = (client.get(adres) if islem == "detay"
             else client.post(adres, data={"status": "closed", "owner_note": "ele geçirildi"}))
    assert cevap.status_code == 404
    kayit = db.session.get(Ticket, veri["kayit_b"])
    assert (kayit.status, kayit.owner_note) == ("open", "")


@pytest.mark.parametrize("data", [{"status": "silindi", "owner_note": ""},
                                  {"status": "closed", "owner_note": "x" * 2001}])
def test_gecersiz_guncelleme_reddedilir(app, veri, data):
    client = _giris(app)
    cevap = client.post(f"/owner/tickets/{veri['kayit_a']}", data=data, follow_redirects=True)
    assert "Durum ya da not geçersiz." in cevap.get_data(as_text=True)
    assert db.session.get(Ticket, veri["kayit_a"]).status == "open"


def test_servis_dogrulamasi(veri):
    with pytest.raises(ValueError):
        tickets.update_ticket(business_id=veri["a"], ticket_id=veri["kayit_a"], status="x", owner_note="")
    with pytest.raises(ValueError):
        tickets.list_tickets(business_id=veri["a"], status="x")
    assert tickets.count_open_tickets(business_id=veri["a"]) == 1


def test_musteri_403(app, veri):
    assert _giris(app, "ayse").get("/owner/tickets").status_code == 403


def test_not_ve_ozet_kacislanir(app, veri):
    client = _giris(app)
    client.post(f"/owner/tickets/{veri['kayit_a']}", data={"status": "open", "owner_note": "<script>x()</script>"})
    assert "<script>x()" not in client.get(f"/owner/tickets/{veri['kayit_a']}").get_data(as_text=True)
