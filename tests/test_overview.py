"""Genel bakış ve hesap sayfaları, Türkiye saati, otomatik adres, uzun sohbet."""
from datetime import datetime

from app.extensions import db
from app.money import saat
from app.services import orders, tenants
from app.services.accounts import create_user
from tests.sahte_llm import cevap


def _siparis(k, isletme="a"):
    return orders.create_order(business_id=k[isletme].id, customer_id=k["ayse"].id,
                               items=[{"description": "Kupa", "quantity": 1, "unit_price_kurus": 18000}])


def test_saat_turkiye_saatiyle():
    assert saat(datetime(2026, 12, 24, 22, 30)) == "25.12.2026 01:30"


def test_sahibin_genel_bakisi_yalnizca_kendi_isletmesi(kullanicilar, giris):
    kendi = _siparis(kullanicilar)
    baska = _siparis(kullanicilar, "b")
    baska.reference_code = "PL-BASKA"
    db.session.commit()
    html = giris("sahip_a").get("/me").get_data(as_text=True)
    assert "Hazırlanan sipariş" in html and "Açık destek kaydı" in html
    assert kendi.reference_code in html and saat(kendi.created_at) in html
    assert "PL-BASKA" not in html


def test_siparissiz_isletmenin_genel_bakisi_acilir(kullanicilar, giris):
    yanit = giris("sahip_a").get("/me")
    assert yanit.status_code == 200 and "Henüz sipariş yok" in yanit.get_data(as_text=True)


def test_musteri_daha_once_calistigi_isletmeye_ulasir(kullanicilar, giris):
    ayse = giris("ayse")
    assert "/b/isletme-a" not in ayse.get("/me").get_data(as_text=True)
    _siparis(kullanicilar)
    html = ayse.get("/me").get_data(as_text=True)
    assert 'href="/b/isletme-a"' in html and "/b/isletme-b" not in html


def test_adres_bos_birakilirsa_isletme_adindan_uretilir(app):
    for i, beklenen in enumerate(["gul-cicekcilik", "gul-cicekcilik-2"]):
        sahip = create_user(f"cicekci{i}", "Parola123!", "owner")
        assert tenants.create_business(sahip, "Gül Çiçekçilik", "").slug == beklenen
    for ad, beklenen in [("API", "isletme-api"), ("İĞ", "isletme-ig"), ("!!", "isletme")]:
        assert tenants.slug_oner(ad) == beklenen
    uzun = tenants.slug_oner("Çok uzun " * 20)
    assert tenants.slug_hatasi(uzun) is None


def test_ayni_konusmada_kirk_soru_sorulabilir(kullanicilar, giris, sahte_llm):
    ayse = giris("ayse")
    model = sahte_llm(cevap("Tamam."))
    konusma = None
    for i in range(40):
        govde = {"message": f"soru {i}", **({"conversation_id": konusma} if konusma else {})}
        yanit = ayse.post("/api/b/isletme-a/chat", json=govde)
        assert yanit.status_code == 200, (i, yanit.get_json())
        konusma = yanit.get_json()["data"]["conversation_id"]
        son = model.istekler[-1]["messages"]
        assert son[-1]["content"] == f"soru {i}"


def test_favicon_adresi(client):
    yanit = client.get("/favicon.ico")
    assert yanit.status_code == 302 and yanit.location.endswith("/static/favicon.svg")


def test_sohbet_sayfasi_yenilenince_ayni_konusma_icin_adres_verir(kullanicilar, giris):
    ayse = giris("ayse")
    tam = ayse.get("/b/isletme-a").get_data(as_text=True)
    assert 'data-sayfa="/b/isletme-a"' in tam and "data-yeni-sohbet hidden" in tam
    assert "data-sayfa" not in ayse.get("/b/isletme-a/embed").get_data(as_text=True)
