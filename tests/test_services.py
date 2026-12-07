"""Servis katmani testleri (SD-04/A): isletme ve musteri ayrimi."""
import pytest
from datetime import datetime

from app.extensions import db
from app.models import Business, Order, User
from app.services import orders
from app.services._scope import require_id


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    sahip_a = _kullanici("sahip_a", "owner")
    sahip_b = _kullanici("sahip_b", "owner")
    m1 = _kullanici("m1", "customer")
    m2 = _kullanici("m2", "customer")
    a = Business(owner=sahip_a, name="A", slug="isletme-a")
    b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([a, b])
    db.session.commit()

    s_a_m1 = Order(business_id=a.id, customer_id=m1.id, reference_code="PL-2412-0007",
                   created_at=datetime(2026, 12, 1))
    s_a_m1_yeni = Order(business_id=a.id, customer_id=m1.id, reference_code="PL-2412-0009",
                        created_at=datetime(2026, 12, 5))
    # ayni kod, farkli isletme
    s_b_m1 = Order(business_id=b.id, customer_id=m1.id, reference_code="PL-2412-0007",
                   created_at=datetime(2026, 12, 2))
    s_a_m2 = Order(business_id=a.id, customer_id=m2.id, reference_code="PL-2412-0008",
                   created_at=datetime(2026, 12, 3))
    db.session.add_all([s_a_m1, s_a_m1_yeni, s_b_m1, s_a_m2])
    db.session.commit()
    return {
        "a": a, "b": b, "m1": m1, "m2": m2,
        "s_a_m1": s_a_m1, "s_a_m1_yeni": s_a_m1_yeni,
        "s_b_m1": s_b_m1, "s_a_m2": s_a_m2,
    }


def test_require_id_gecerli_tamsayiyi_dondurur():
    assert require_id(5, "business_id") == 5


@pytest.mark.parametrize("deger", [None, "1", True, False, 0, -3, 1.0])
def test_require_id_gecersiz_degerde_valueerror(deger):
    with pytest.raises(ValueError):
        require_id(deger, "business_id")


def test_musteri_kendi_siparisini_bulur(veri):
    siparis = orders.get_customer_order(
        business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code="PL-2412-0007"
    )
    assert siparis.id == veri["s_a_m1"].id


def test_siparis_kodu_bosluk_ve_harf_duyarsiz(veri):
    siparis = orders.get_customer_order(
        business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code=" pl-2412-0007 "
    )
    assert siparis.id == veri["s_a_m1"].id


def test_ayni_kod_baska_isletmede_karismaz(veri):
    siparis = orders.get_customer_order(
        business_id=veri["b"].id, customer_id=veri["m1"].id, reference_code="PL-2412-0007"
    )
    assert siparis.id == veri["s_b_m1"].id


def test_baska_musterinin_siparisi_bulunamaz(veri):
    assert orders.get_customer_order(
        business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code="PL-2412-0008"
    ) is None


def test_baska_isletmenin_siparisi_bulunamaz(veri):
    assert orders.get_customer_order(
        business_id=veri["b"].id, customer_id=veri["m2"].id, reference_code="PL-2412-0008"
    ) is None


def test_olmayan_isletme_bos_sonuc(veri):
    assert orders.get_customer_order(
        business_id=9999, customer_id=veri["m1"].id, reference_code="PL-2412-0007"
    ) is None
    assert orders.list_customer_orders(business_id=9999, customer_id=veri["m1"].id) == []
    assert orders.list_orders(business_id=9999) == []
    assert orders.get_order(business_id=9999, order_id=veri["s_a_m1"].id) is None


@pytest.mark.parametrize("kod", ["", "   ", None, 123])
def test_bos_veya_metin_olmayan_kod_none(veri, kod):
    assert orders.get_customer_order(
        business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code=kod
    ) is None


def test_musteri_siparisleri_yeniden_eskiye(veri):
    siparisler = orders.list_customer_orders(business_id=veri["a"].id, customer_id=veri["m1"].id)
    assert [s.id for s in siparisler] == [veri["s_a_m1_yeni"].id, veri["s_a_m1"].id]


def test_isletme_siparisleri_sadece_kendi(veri):
    siparisler = orders.list_orders(business_id=veri["a"].id)
    assert [s.id for s in siparisler] == [
        veri["s_a_m1_yeni"].id, veri["s_a_m2"].id, veri["s_a_m1"].id
    ]


def test_get_order_baska_isletmenin_siparisini_vermez(veri):
    assert orders.get_order(business_id=veri["a"].id, order_id=veri["s_b_m1"].id) is None
    assert orders.get_order(business_id=veri["b"].id, order_id=veri["s_b_m1"].id).id == veri["s_b_m1"].id


@pytest.mark.parametrize("kotu", [None, "1", True, 0])
def test_siparis_fonksiyonlari_gecersiz_kimlikte_valueerror(veri, kotu):
    with pytest.raises(ValueError):
        orders.get_customer_order(business_id=kotu, customer_id=veri["m1"].id, reference_code="X")
    with pytest.raises(ValueError):
        orders.get_customer_order(business_id=veri["a"].id, customer_id=kotu, reference_code="X")
    with pytest.raises(ValueError):
        orders.list_customer_orders(business_id=kotu, customer_id=veri["m1"].id)
    with pytest.raises(ValueError):
        orders.list_orders(business_id=kotu)
    with pytest.raises(ValueError):
        orders.get_order(business_id=veri["a"].id, order_id=kotu)


def test_siparis_fonksiyonlari_isimli_parametre_zorunlu(veri):
    with pytest.raises(TypeError):
        orders.get_order(veri["a"].id, veri["s_a_m1"].id)


def test_kucuk_harfle_kayitli_kod_da_bulunur(veri):
    eski = Order(business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code=" pl-eski-01 ")
    db.session.add(eski)
    db.session.commit()
    siparis = orders.get_customer_order(
        business_id=veri["a"].id, customer_id=veri["m1"].id, reference_code="PL-ESKI-01"
    )
    assert siparis.id == eski.id
