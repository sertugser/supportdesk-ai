"""Ana sayfa "Bir soru nasıl cevaplanır?" bölümü: örnekler demo verisiyle tutarlı olsun."""
import html
import re
from pathlib import Path

import pytest

from app.agent.tools import create_ticket
from app.extensions import db
from app.models import Business, Order, PricingRule
from app.services import pricing

KOK = Path(__file__).resolve().parents[1]
JS = (KOK / "app" / "static" / "js" / "akis.js").read_text(encoding="utf-8")


@pytest.fixture
def sayfa(client):
    return html.unescape(client.get("/").get_data(as_text=True))


@pytest.fixture
def demo(app):
    from scripts.seed import seed
    seed(reset=True)
    return db.session.query(Business).filter_by(slug="printlab-3d").one()


def test_bolum_uc_akis_ve_dort_adim(sayfa):
    assert "Bir soru nasıl cevaplanır?" in sayfa
    assert len(re.findall(r'role="tab"', sayfa)) == 3
    assert len(re.findall(r'role="tabpanel"', sayfa)) == 3
    assert sayfa.count('class="akis-adim"') == 12
    for arac in ("get_order_status", "estimate_price", "create_ticket"):
        assert arac in sayfa
    assert "js/akis.js" in sayfa


def test_sekmeler_erisilebilir(sayfa):
    for kimlik in ("siparis", "fiyat", "kayit"):
        assert f'aria-controls="akis-{kimlik}"' in sayfa
        assert f'aria-labelledby="akis-{kimlik}-sekme"' in sayfa
    assert sayfa.count('aria-selected="true"') == 1


def test_fiyat_ornegi_fiyat_motoruyla_ayni(sayfa, demo):
    kural = db.session.query(PricingRule).filter_by(business_id=demo.id, name="PLA baskı").one()
    hesap = pricing.calculate(kural, {"gram": 200, "saat": 3})
    assert hesap.adimlar[-1] == "Tahmini toplam: 425,00 TL"
    for adim in hesap.adimlar:
        assert f"<li>{adim}</li>" in sayfa, adim
    assert '"rule": "PLA baskı", "values": {"gram": 200, "saat": 3}' in sayfa


def test_siparis_ornegi_demo_verisinde_kargoda(sayfa, demo):
    siparis = (db.session.query(Order).filter(Order.business_id == demo.id,
                                              Order.reference_code.like("%-0002")).one())
    assert (siparis.customer.username, siparis.status, siparis.total_kurus) == ("mehmet", "shipped", 45000)
    assert "Durum: Kargoda" in sayfa and "Tutar: 450,00 TL" in sayfa
    assert re.search(r"PL-\d{4}-0002 siparişim nerede\?", sayfa)


def test_kayit_ornegi_yuksek_oncelikli(sayfa):
    assert create_ticket.priority_for("Kırık ürün", "Ürün kırık geldi…") == "high"
    assert "Kayıt: DK-0001" in sayfa and "Öncelik: Yüksek" in sayfa


def test_animasyon_js_olmadan_ve_hareket_azaltilinca_kapali():
    assert "prefers-reduced-motion" in JS and "akis-hazir" in JS
    css = (KOK / "app" / "static" / "css" / "ana-sayfa.css").read_text(encoding="utf-8")
    # Adımları gizleyen kural yalnızca JS'in eklediği sınıfla çalışır.
    assert ".akis-hazir .akis-adim { opacity: 0;" in css
    assert not re.search(r"^\.akis-adim \{[^}]*opacity: 0", css, re.M)
    assert "innerHTML" not in JS
