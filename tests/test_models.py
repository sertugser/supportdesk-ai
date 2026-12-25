"""Veri modeli testleri (SD-01/E): yabancı anahtarlar, işletme ayrımı, init-db."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import (
    Business,
    Conversation,
    Message,
    Order,
    OrderItem,
    Product,
    User,
)

BEKLENEN_TABLOLAR = {
    "users", "businesses", "products", "pricing_rules", "knowledge_entries",
    "orders", "order_items", "order_status_history", "conversations",
    "messages", "tickets", "ticket_replies", "feedback", "eval_runs",
    "api_keys", "api_requests",
}


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    sahip_a = _kullanici("sahip_a", "owner")
    sahip_b = _kullanici("sahip_b", "owner")
    musteri = _kullanici("musteri", "customer")
    isletme_a = Business(owner=sahip_a, name="A", slug="isletme-a")
    isletme_b = Business(owner=sahip_b, name="B", slug="isletme-b")
    db.session.add_all([isletme_a, isletme_b])
    db.session.commit()
    return {"a": isletme_a, "b": isletme_b, "musteri": musteri}


def test_sqlite_yabanci_anahtar_kontrolu_acik(app):
    assert db.session.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_yabanci_anahtar_ihlali_hata_veriyor(app):
    db.session.add(Product(business_id=9999, name="Olmayan işletmenin ürünü"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_kalem_baska_isletmenin_siparisine_baglanamaz(veri):
    siparis = Order(business_id=veri["a"].id, customer_id=veri["musteri"].id, reference_code="A-1")
    db.session.add(siparis)
    db.session.commit()

    db.session.add(OrderItem(business_id=veri["b"].id, order_id=siparis.id, description="Sızma denemesi"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_kalem_baska_isletmenin_urununu_kullanamaz(veri):
    urun_b = Product(business_id=veri["b"].id, name="B ürünü")
    siparis = Order(business_id=veri["a"].id, customer_id=veri["musteri"].id, reference_code="A-1")
    db.session.add_all([urun_b, siparis])
    db.session.commit()

    siparis.items.append(OrderItem(product_id=urun_b.id, description="Yanlış ürün"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_iliski_ust_kaydin_business_id_degerini_kopyalar(veri):
    konusma = Conversation(business_id=veri["a"].id, customer_id=veri["musteri"].id)
    konusma.messages.append(Message(role="user", content="Merhaba"))
    db.session.add(konusma)
    db.session.commit()

    assert konusma.messages[0].business_id == veri["a"].id


def test_siparis_referansi_isletme_basina_benzersiz(veri):
    musteri_id = veri["musteri"].id
    db.session.add_all([
        Order(business_id=veri["a"].id, customer_id=musteri_id, reference_code="REF-1"),
        Order(business_id=veri["b"].id, customer_id=musteri_id, reference_code="REF-1"),
    ])
    db.session.commit()  # farklı işletmelerde aynı kod serbest

    db.session.add(Order(business_id=veri["a"].id, customer_id=musteri_id, reference_code="REF-1"))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_gecersiz_durum_reddediliyor(veri):
    db.session.add(Order(
        business_id=veri["a"].id, customer_id=veri["musteri"].id,
        reference_code="A-2", status="kayboldu",
    ))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_bir_sahibin_tek_isletmesi_olabilir(veri):
    db.session.add(Business(owner_id=veri["a"].owner_id, name="İkinci", slug="ikinci"))
    with pytest.raises(IntegrityError):
        db.session.commit()


class _DosyaConfig(TestConfig):
    SQLALCHEMY_DATABASE_URI = None


def _dosya_uygulamasi(tmp_path):
    yol = tmp_path / "deneme.db"
    _DosyaConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{yol.as_posix()}"
    return create_app(_DosyaConfig), yol


def test_init_db_bos_veritabani_olusturur(tmp_path):
    uygulama, yol = _dosya_uygulamasi(tmp_path)
    sonuc = uygulama.test_cli_runner().invoke(args=["init-db"])

    assert sonuc.exit_code == 0, sonuc.output
    assert yol.exists()
    with uygulama.app_context():
        assert set(inspect(db.engine).get_table_names()) == BEKLENEN_TABLOLAR
        assert db.session.query(User).count() == 0
        db.engine.dispose()


def test_drop_db_tablolari_siler(tmp_path):
    uygulama, _ = _dosya_uygulamasi(tmp_path)
    calistirici = uygulama.test_cli_runner()
    calistirici.invoke(args=["init-db"])
    sonuc = calistirici.invoke(args=["drop-db", "--yes"])

    assert sonuc.exit_code == 0, sonuc.output
    with uygulama.app_context():
        assert inspect(db.engine).get_table_names() == []
        db.engine.dispose()
