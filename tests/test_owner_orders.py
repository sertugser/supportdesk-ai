"""İşletme paneli: sipariş yönetimi (SD-09/B)."""
from datetime import date, datetime

import pytest
from flask import g

from app.agent.tools import order_status
from app.extensions import db
from app.models import Business, Order, Product, User
from app.services import orders
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a = create_user("sahip_a", SIFRE, "owner")
    sahip_b = create_user("sahip_b", SIFRE, "owner")
    musteri = create_user("musteri", SIFRE, "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()
    kupa = Product(business_id=a.id, name="Kupa", unit_price_kurus=5000)
    b_urunu = Product(business_id=b.id, name="B ürünü", unit_price_kurus=1)
    db.session.add_all([kupa, b_urunu])
    db.session.commit()
    return {"a": a.id, "b": b.id, "musteri": musteri.id, "kupa": kupa.id, "b_urunu": b_urunu.id}


def _giris(app, ad="sahip_a"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def _form(*kalemler, musteri="musteri", teslim=""):
    govde = {"customer": musteri, "estimated_delivery": teslim}
    for sira, kalem in enumerate(kalemler):
        for alan, deger in kalem.items():
            govde[f"items-{sira}-{alan}"] = str(deger)
    return govde


def _siparisler(veri, isletme="a"):
    return orders.list_orders(business_id=veri[isletme])


def _olustur(veri, **ek):
    return orders.create_order(business_id=veri["a"], customer_id=veri["musteri"],
                               items=[{"product_id": veri["kupa"], "quantity": 1}], **ek)


def test_siparis_olusturma_kod_kalem_ve_toplam(app, veri):
    cevap = _giris(app).post("/owner/orders/new", data=_form(
        {"product_id": veri["kupa"], "quantity": 2},
        {"description": "Özel tasarım", "quantity": 1, "price": "150,50"},
        teslim="2026-12-20"))
    assert cevap.status_code == 302
    [s] = _siparisler(veri)
    assert s.reference_code.startswith("PL-") and s.reference_code.endswith("-0001")
    assert (s.status, s.total_kurus, s.estimated_delivery) == (
        "preparing", 2 * 5000 + 15050, date(2026, 12, 20))
    assert [(k.description, k.quantity, k.unit_price_kurus, k.line_total_kurus)
            for k in s.items] == [("Kupa", 2, 5000, 10000), ("Özel tasarım", 1, 15050, 15050)]
    assert [h.status for h in s.status_history] == ["preparing"]


def test_referans_kodu_isletme_basina_ve_ay_icinde_sirali(app, veri):
    simdi = datetime(2026, 12, 13)
    assert _olustur(veri, now=simdi).reference_code == "PL-2612-0001"
    assert _olustur(veri, now=simdi).reference_code == "PL-2612-0002"
    assert _olustur(veri, now=datetime(2027, 1, 2)).reference_code == "PL-2701-0001"


@pytest.mark.parametrize("govde,mesaj", [
    (_form({"product_id": "", "quantity": "", "price": ""}), "En az bir kalem"),
    (_form(), "En az bir kalem"),
    (_form({"description": "x", "price": "1"}), "Adet"),
    (_form({"description": "x", "quantity": 0, "price": "1"}), "Adet"),
    (_form({"description": "x", "quantity": 1}), "fiyat"),
    (_form({"description": "x", "quantity": 1, "price": "-1"}), "negatif"),
    (_form({"quantity": 1, "price": "1"}), "Ürün seçin ya da açıklama"),
    (_form({"description": "x", "quantity": 1, "price": "1"}, musteri="yok"), "müşteri bulunamadı"),
    (_form({"description": "x", "quantity": 1, "price": "1"}, musteri="sahip_b"),
     "müşteri bulunamadı"),
])
def test_form_dogrulamasi(app, veri, govde, mesaj):
    cevap = _giris(app).post("/owner/orders/new", data=govde)
    assert cevap.status_code == 200
    assert mesaj in cevap.get_data(as_text=True)
    assert db.session.query(Order).count() == 0


def test_baska_isletmenin_urunuyle_siparis_olusmaz(app, veri):
    cevap = _giris(app).post("/owner/orders/new", data=_form(
        {"product_id": veri["b_urunu"], "quantity": 1}))
    assert cevap.status_code == 200
    assert db.session.query(Order).count() == 0


def test_durum_degisince_gecmis_updated_at_ve_musteri_yeni_durumu_gorur(app, veri):
    siparis = _olustur(veri)
    siparis.updated_at = datetime(2026, 1, 1)
    db.session.commit()
    client = _giris(app)
    assert client.post(f"/owner/orders/{siparis.id}/status",
                       data={"status": "shipped", "note": "Kargoya verildi"}).status_code == 302
    db.session.refresh(siparis)
    assert siparis.status == "shipped" and siparis.updated_at > datetime(2026, 1, 1)
    assert [(h.status, h.note) for h in siparis.status_history] == [
        ("preparing", ""), ("shipped", "Kargoya verildi")]
    sonuc = order_status.run({"reference_code": siparis.reference_code},
                             business_id=veri["a"], customer_id=veri["musteri"])
    assert sonuc["data"]["status_label"] == "Kargoda"


def test_ayni_durum_tekrar_secilirse_gecmis_buyumez(app, veri):
    siparis = _olustur(veri)
    _giris(app).post(f"/owner/orders/{siparis.id}/status", data={"status": "preparing"})
    assert len(siparis.status_history) == 1


def test_gecersiz_durum_reddedilir(app, veri):
    siparis = _olustur(veri)
    cevap = _giris(app).post(f"/owner/orders/{siparis.id}/status", data={"status": "uçtu"})
    assert cevap.status_code == 400
    assert siparis.status == "preparing"


def test_liste_duruma_gore_filtrelenir(app, veri):
    ilk, ikinci = _olustur(veri), _olustur(veri)
    orders.update_order_status(business_id=veri["a"], order_id=ikinci.id, status="shipped")
    client = _giris(app)
    hepsi = client.get("/owner/orders").get_data(as_text=True)
    assert ilk.reference_code in hepsi and ikinci.reference_code in hepsi
    kargoda = client.get("/owner/orders?status=shipped").get_data(as_text=True)
    assert ikinci.reference_code in kargoda and ilk.reference_code not in kargoda
    assert client.get("/owner/orders?status=bozuk").status_code == 200


def test_detay_sayfasi_kalemleri_ve_gecmisi_gosterir(app, veri):
    siparis = _olustur(veri)
    sayfa = _giris(app).get(f"/owner/orders/{siparis.id}").get_data(as_text=True)
    assert "Kupa" in sayfa and "50,00 TL" in sayfa and "musteri" in sayfa
    assert "Hazırlanıyor" in sayfa


def test_baska_isletmenin_siparisi_404(app, veri):
    siparis = _olustur(veri)
    client = _giris(app, "sahip_b")
    assert client.get(f"/owner/orders/{siparis.id}").status_code == 404
    assert client.post(f"/owner/orders/{siparis.id}/status",
                       data={"status": "cancelled"}).status_code == 404
    assert siparis.status == "preparing"
    assert siparis.reference_code not in client.get("/owner/orders").get_data(as_text=True)


def test_musteri_panele_giremez(app, veri):
    client = _giris(app, "musteri")
    assert client.get("/owner/orders").status_code == 403
    assert client.post("/owner/orders/new", data=_form()).status_code == 403
    assert db.session.query(User).count() == 3
