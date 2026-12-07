"""Servis katmani testleri (SD-04/A): isletme ve musteri ayrimi."""
import pytest
from datetime import datetime

from app.extensions import db
from app.models import Business, Conversation, KnowledgeEntry, Order, Product, Ticket, User
from app.services import knowledge, orders, products, tickets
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


@pytest.mark.parametrize("deger", [None, "1", True, False, 0, -3, 1.0, 2**63])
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


@pytest.mark.parametrize("kotu", [None, "1", True, 0, 2**63])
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


@pytest.fixture
def katalog(veri):
    a, b = veri["a"], veri["b"]
    u_a_kalem = Product(business_id=a.id, name="Kalem", unit_price_kurus=1250)
    u_a_defter = Product(business_id=a.id, name="Defter", unit_price_kurus=4000)
    u_a_pasif = Product(business_id=a.id, name="Eski urun", is_active=False)
    u_b_kalem = Product(business_id=b.id, name="Kalem", unit_price_kurus=900)
    k_a_iade = KnowledgeEntry(business_id=a.id, title="Iade", content="14 gun")
    k_a_kargo = KnowledgeEntry(business_id=a.id, title="Kargo", content="2 gun")
    k_b_iade = KnowledgeEntry(business_id=b.id, title="Iade", content="30 gun")
    db.session.add_all([u_a_kalem, u_a_defter, u_a_pasif, u_b_kalem,
                        k_a_iade, k_a_kargo, k_b_iade])
    db.session.commit()
    return {
        **veri,
        "u_a_kalem": u_a_kalem, "u_a_defter": u_a_defter,
        "u_a_pasif": u_a_pasif, "u_b_kalem": u_b_kalem,
        "k_a_iade": k_a_iade, "k_a_kargo": k_a_kargo, "k_b_iade": k_b_iade,
    }


def test_urunler_ada_gore_ve_sadece_aktif(katalog):
    urunler = products.list_products(business_id=katalog["a"].id)
    assert [u.name for u in urunler] == ["Defter", "Kalem"]


def test_pasif_urun_varsayilan_gizli(katalog):
    urunler = products.list_products(business_id=katalog["a"].id, include_inactive=True)
    assert [u.name for u in urunler] == ["Defter", "Eski urun", "Kalem"]
    assert products.get_product(
        business_id=katalog["a"].id, product_id=katalog["u_a_pasif"].id
    ) is None
    assert products.get_product(
        business_id=katalog["a"].id, product_id=katalog["u_a_pasif"].id, include_inactive=True
    ).id == katalog["u_a_pasif"].id


def test_baska_isletmenin_urunu_gelmez(katalog):
    assert products.get_product(
        business_id=katalog["a"].id, product_id=katalog["u_b_kalem"].id
    ) is None
    urunler = products.list_products(business_id=katalog["b"].id)
    assert [u.id for u in urunler] == [katalog["u_b_kalem"].id]


def test_bilgi_kayitlari_basliga_gore_ve_sadece_kendi(katalog):
    kayitlar = knowledge.list_entries(business_id=katalog["a"].id)
    assert [k.title for k in kayitlar] == ["Iade", "Kargo"]
    assert [k.content for k in kayitlar] == ["14 gun", "2 gun"]


def test_baska_isletmenin_bilgi_kaydi_gelmez(katalog):
    assert knowledge.get_entry(
        business_id=katalog["a"].id, entry_id=katalog["k_b_iade"].id
    ) is None
    assert knowledge.get_entry(
        business_id=katalog["b"].id, entry_id=katalog["k_b_iade"].id
    ).content == "30 gun"


def test_katalog_olmayan_isletme_bos(katalog):
    assert products.list_products(business_id=9999) == []
    assert knowledge.list_entries(business_id=9999) == []


@pytest.mark.parametrize("kotu", [None, "1", True, 0, 2**63])
def test_katalog_fonksiyonlari_gecersiz_kimlikte_valueerror(katalog, kotu):
    with pytest.raises(ValueError):
        products.list_products(business_id=kotu)
    with pytest.raises(ValueError):
        products.get_product(business_id=katalog["a"].id, product_id=kotu)
    with pytest.raises(ValueError):
        knowledge.list_entries(business_id=kotu)
    with pytest.raises(ValueError):
        knowledge.get_entry(business_id=katalog["a"].id, entry_id=kotu)


@pytest.fixture
def konusmalar(veri):
    a, b, m1, m2 = veri["a"], veri["b"], veri["m1"], veri["m2"]
    k_a_m1 = Conversation(business_id=a.id, customer_id=m1.id)
    k_a_m2 = Conversation(business_id=a.id, customer_id=m2.id)
    k_b_m1 = Conversation(business_id=b.id, customer_id=m1.id)
    k_a_m1_iki = Conversation(business_id=a.id, customer_id=m1.id)
    db.session.add_all([k_a_m1, k_a_m2, k_b_m1, k_a_m1_iki])
    db.session.commit()
    return {
        **veri,
        "k_a_m1": k_a_m1, "k_a_m2": k_a_m2,
        "k_b_m1": k_b_m1, "k_a_m1_iki": k_a_m1_iki,
    }


def _ac(d, konusma="k_a_m1", isletme="a", musteri="m1", **kw):
    kw.setdefault("subject", "Kargo gecikti")
    kw.setdefault("summary", "Siparis 5 gundur yolda")
    return tickets.open_or_update_ticket(
        business_id=d[isletme].id, customer_id=d[musteri].id,
        conversation_id=d[konusma].id, **kw,
    )


def test_yeni_kayit_dogru_isletme_ve_musteriyle_acilir(konusmalar):
    kayit, yeni = _ac(konusmalar)
    assert yeni is True
    assert kayit.business_id == konusmalar["a"].id
    assert kayit.customer_id == konusmalar["m1"].id
    assert kayit.conversation_id == konusmalar["k_a_m1"].id
    assert kayit.subject == "Kargo gecikti"
    assert kayit.summary == "Siparis 5 gundur yolda"
    assert kayit.priority == "normal"
    assert kayit.status == "open"
    assert kayit.reference_code == "DK-0001"


def test_ikinci_cagri_ayni_kaydi_gunceller(konusmalar):
    _ac(konusmalar)
    kayit, yeni = _ac(konusmalar, subject="Yeni konu", summary="Yeni ozet")
    assert yeni is False
    assert kayit.subject == "Yeni konu"
    assert kayit.summary == "Yeni ozet"
    assert kayit.reference_code == "DK-0001"
    assert db.session.query(Ticket).count() == 1


def test_baska_musterinin_konusmasina_kayit_acilmaz(konusmalar):
    assert _ac(konusmalar, konusma="k_a_m2", musteri="m1") == (None, False)
    assert db.session.query(Ticket).count() == 0


def test_baska_isletmenin_konusmasina_kayit_acilmaz(konusmalar):
    assert _ac(konusmalar, konusma="k_b_m1", isletme="a", musteri="m1") == (None, False)
    assert db.session.query(Ticket).count() == 0


def test_olmayan_konusmaya_kayit_acilmaz(konusmalar):
    assert tickets.open_or_update_ticket(
        business_id=konusmalar["a"].id, customer_id=konusmalar["m1"].id,
        conversation_id=99999, subject="x", summary="y",
    ) == (None, False)


def test_kayit_kodu_isletme_basina_sirali(konusmalar):
    assert _ac(konusmalar)[0].reference_code == "DK-0001"
    assert _ac(konusmalar, konusma="k_a_m2", musteri="m2")[0].reference_code == "DK-0002"
    assert _ac(konusmalar, konusma="k_b_m1", isletme="b", musteri="m1")[0].reference_code == "DK-0001"
    assert _ac(konusmalar, konusma="k_a_m1_iki")[0].reference_code == "DK-0003"


def test_oncelik_dusurulmez(konusmalar):
    _ac(konusmalar, priority="high")
    kayit, _ = _ac(konusmalar, priority="low")
    assert kayit.priority == "high"
    kayit, _ = _ac(konusmalar, priority="high")
    assert kayit.priority == "high"


def test_oncelik_yukseltilir(konusmalar):
    _ac(konusmalar, priority="low")
    kayit, _ = _ac(konusmalar, priority="normal")
    assert kayit.priority == "normal"


def test_kapali_kayit_yeniden_acilir(konusmalar):
    kayit, _ = _ac(konusmalar)
    kayit.status = "closed"
    db.session.commit()
    kayit, yeni = _ac(konusmalar)
    assert kayit.status == "open"
    assert yeni is False


def test_islemdeki_kayit_durumu_korunur(konusmalar):
    kayit, _ = _ac(konusmalar)
    kayit.status = "in_progress"
    db.session.commit()
    kayit, yeni = _ac(konusmalar)
    assert kayit.status == "in_progress"
    assert yeni is False


def test_uzun_konu_200_karaktere_kirpilir(konusmalar):
    kayit, _ = _ac(konusmalar, subject="x" * 250)
    assert len(kayit.subject) == 200


@pytest.mark.parametrize("konu", ["", "   ", None])
def test_bos_konu_valueerror(konusmalar, konu):
    with pytest.raises(ValueError):
        _ac(konusmalar, subject=konu)
    assert db.session.query(Ticket).count() == 0


@pytest.mark.parametrize("oncelik", ["urgent", "", None, "HIGH"])
def test_gecersiz_oncelik_valueerror(konusmalar, oncelik):
    with pytest.raises(ValueError):
        _ac(konusmalar, priority=oncelik)
    assert db.session.query(Ticket).count() == 0


def test_kayit_listesi_ve_getir_isletmeye_gore(konusmalar):
    ilk, _ = _ac(konusmalar)
    ikinci, _ = _ac(konusmalar, konusma="k_a_m2", musteri="m2")
    b_kayit, _ = _ac(konusmalar, konusma="k_b_m1", isletme="b", musteri="m1")
    assert [t.id for t in tickets.list_tickets(business_id=konusmalar["a"].id)] == [ikinci.id, ilk.id]
    assert tickets.get_ticket(business_id=konusmalar["a"].id, ticket_id=b_kayit.id) is None
    assert tickets.get_ticket(business_id=konusmalar["b"].id, ticket_id=b_kayit.id).id == b_kayit.id
    assert tickets.list_tickets(business_id=9999) == []


@pytest.mark.parametrize("kotu", [None, "1", True, 0, 2**63])
def test_kayit_fonksiyonlari_gecersiz_kimlikte_valueerror(konusmalar, kotu):
    with pytest.raises(ValueError):
        tickets.open_or_update_ticket(
            business_id=kotu, customer_id=konusmalar["m1"].id,
            conversation_id=konusmalar["k_a_m1"].id, subject="x", summary="y",
        )
    with pytest.raises(ValueError):
        tickets.open_or_update_ticket(
            business_id=konusmalar["a"].id, customer_id=kotu,
            conversation_id=konusmalar["k_a_m1"].id, subject="x", summary="y",
        )
    with pytest.raises(ValueError):
        tickets.open_or_update_ticket(
            business_id=konusmalar["a"].id, customer_id=konusmalar["m1"].id,
            conversation_id=kotu, subject="x", summary="y",
        )
    with pytest.raises(ValueError):
        tickets.list_tickets(business_id=kotu)
    with pytest.raises(ValueError):
        tickets.get_ticket(business_id=konusmalar["a"].id, ticket_id=kotu)


@pytest.mark.parametrize("ozet", [None, 123, ["x"]])
def test_metin_olmayan_ozet_valueerror_ve_eski_ozet_korunur(konusmalar, ozet):
    kayit, _ = _ac(konusmalar)
    with pytest.raises(ValueError):
        _ac(konusmalar, summary=ozet)
    db.session.refresh(kayit)
    assert kayit.summary == "Siparis 5 gundur yolda"


def test_kod_cakismasinda_geri_alinir_ve_yeniden_denenir(konusmalar, monkeypatch):
    _ac(konusmalar)  # DK-0001
    gercek = tickets._sonraki_kod
    cagri = {"n": 0}

    def eski_kod(business_id):
        # Eşzamanlı başka bir istek aynı numarayı almış gibi: ilk denemede dolu kod.
        cagri["n"] += 1
        return "DK-0001" if cagri["n"] == 1 else gercek(business_id)

    monkeypatch.setattr(tickets, "_sonraki_kod", eski_kod)
    kayit, yeni = _ac(konusmalar, konusma="k_a_m2", musteri="m2")
    assert yeni is True
    assert kayit.reference_code == "DK-0002"
    assert db.session.query(Ticket).count() == 2
