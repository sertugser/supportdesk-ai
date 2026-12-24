"""Sohbet öneri düğmeleri: işletmenin ve müşterinin gerçek verisinden örnek sorular."""
import re
from pathlib import Path

import pytest

from app.agent.tools import registry
from app.extensions import db
from app.models import Business, Conversation, KnowledgeEntry, PricingRule, User
from app.services import chat_suggestions, orders, products

TUM_ARACLAR = ("get_order_status", "estimate_price", "search_knowledge", "create_ticket")
JS = (Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "chat.js").read_text(encoding="utf-8")


def _oner(k, musteri="ayse", tools=TUM_ARACLAR):
    return chat_suggestions.suggestions(business_id=k["a"].id, customer_id=k[musteri].id, tools=tools)


def _siparis(k, durum="preparing"):
    siparis = orders.create_order(business_id=k["a"].id, customer_id=k["ayse"].id,
                                  items=[{"description": "Kupa", "quantity": 1, "unit_price_kurus": 5000}])
    if durum != "preparing":
        orders.update_order_status(business_id=k["a"].id, order_id=siparis.id, status=durum)
    return siparis


def _kural(k, ad="PLA baskı", tur="linear", params=None):
    params = [{"name": "gram", "unit": "g", "coefficient_kurus": 150},
              {"name": "saat", "unit": "saat", "coefficient_kurus": 2500}] if params is None else params
    db.session.add(PricingRule(business_id=k["a"].id, name=ad, rule_type=tur, base_kurus=5000,
                               parameters=params))
    db.session.commit()


def _bilgi(k, baslik="Teslim süresi"):
    db.session.add(KnowledgeEntry(business_id=k["a"].id, title=baslik, content="3-5 iş günü"))
    db.session.commit()


def test_dort_aracin_her_biri_icin_gercek_veriden_soru(kullanicilar):
    siparis = _siparis(kullanicilar)
    _kural(kullanicilar)
    _bilgi(kullanicilar)
    assert _oner(kullanicilar) == [
        f"{siparis.reference_code} kodlu siparişim ne durumda?",
        "PLA baskı için 200 gram, 3 saat fiyatı ne olur?",
        "Teslim süresi hakkında bilgi verir misiniz?",
        chat_suggestions.YETKILI,
    ]


def test_veri_yoksa_yalnizca_yetkili_onerisi(kullanicilar):
    assert _oner(kullanicilar) == [chat_suggestions.YETKILI]


def test_iptal_siparis_onerilmez_baska_musterinin_siparisi_gorunmez(kullanicilar):
    _siparis(kullanicilar, "cancelled")
    assert _oner(kullanicilar) == [chat_suggestions.YETKILI]
    acik = _siparis(kullanicilar, "shipped")
    assert _oner(kullanicilar)[0].startswith(acik.reference_code)
    assert _oner(kullanicilar, musteri="mehmet") == [chat_suggestions.YETKILI]


def test_kapali_arac_icin_oneri_yok(kullanicilar):
    _siparis(kullanicilar)
    _kural(kullanicilar)
    assert _oner(kullanicilar, tools=("estimate_price",)) == ["PLA baskı için 200 gram, 3 saat fiyatı ne olur?"]
    assert _oner(kullanicilar, tools=()) == []


@pytest.mark.parametrize("tur, params, beklenen", [
    ("fixed", [], "Kartvizit kaç para?"),
    ("per_unit", [{"name": "sayfa", "unit": "sayfa", "coefficient_kurus": 100}],
     "Kartvizit için 50 sayfa fiyatı ne olur?"),
    ("per_unit", [{"name": "miktar", "unit": "kg", "coefficient_kurus": 100}],
     "Kartvizit için 2 kg fiyatı ne olur?"),
    ("per_unit", [{"name": "alan", "unit": "desimetre", "coefficient_kurus": 100}],
     "Kartvizit için fiyat alabilir miyim?"),
])
def test_kural_turune_gore_fiyat_sorusu(kullanicilar, tur, params, beklenen):
    _kural(kullanicilar, "Kartvizit", tur, params)
    assert _oner(kullanicilar, tools=("estimate_price",)) == [beklenen]


def test_bozuk_kural_atlanir_urun_kullanilir(kullanicilar):
    _kural(kullanicilar, "Bozuk", "per_unit", [{"name": "", "coefficient_kurus": 1}])
    products.create_product(business_id=kullanicilar["a"].id, name="Kartvizit", description="",
                            unit_price_kurus=25000, unit_label="100 adet")
    assert _oner(kullanicilar, tools=("estimate_price",)) == ["200 adet Kartvizit kaç para?"]


def test_demo_verisinde_oneriler(app):
    from scripts.seed import seed
    seed(reset=True)
    ayse = db.session.query(User).filter_by(username="ayse").one()
    for slug, fiyat, bilgi in [
        ("printlab-3d", "ABS baskı için 200 gram, 3 saat fiyatı ne olur?",
         "Dosya formatları hakkında bilgi verir misiniz?"),
        ("kagit-kosesi", "Renkli baskı için 50 sayfa fiyatı ne olur?",
         "Kargo hakkında bilgi verir misiniz?"),
    ]:
        isletme = db.session.query(Business).filter_by(slug=slug).one()
        acik = [a.name for a in registry.enabled_tools(isletme)]
        oneriler = chat_suggestions.suggestions(business_id=isletme.id, customer_id=ayse.id, tools=acik)
        assert re.fullmatch(r"PL-\d{4}-\d{4} kodlu siparişim ne durumda\?", oneriler[0])
        assert [oneriler[1]] + oneriler[4:] == [fiyat, bilgi, chat_suggestions.YETKILI]
        assert re.fullmatch(r"\d+00 TL bütçeyle ne önerirsiniz\?", oneriler[2])
        assert re.fullmatch(r"\d+ (adet|makara) .+ sipariş etmek istiyorum\.", oneriler[3])


def _dugmeler(html):
    return re.findall(r"<button[^>]*data-oneri>\s*(.*?)\s*</button>", html)


def test_sohbet_sayfasinda_musteriye_dugmeler(kullanicilar, giris):
    _kural(kullanicilar)
    sayfa = giris("ayse").get("/b/isletme-a").get_data(as_text=True)
    assert _dugmeler(sayfa) == ["PLA baskı için 200 gram, 3 saat fiyatı ne olur?", chat_suggestions.YETKILI]
    assert 'aria-label="Örnek sorular"' in sayfa


def test_gomulu_sohbette_de_dugmeler(kullanicilar, giris):
    sayfa = giris("ayse").get("/b/isletme-a/embed").get_data(as_text=True)
    assert _dugmeler(sayfa) == [chat_suggestions.YETKILI]


def test_isletme_sahibine_ve_devam_eden_sohbette_dugme_yok(kullanicilar, giris):
    assert _dugmeler(giris("sahip_a").get("/b/isletme-a").get_data(as_text=True)) == []
    k = Conversation(business_id=kullanicilar["a"].id, customer_id=kullanicilar["ayse"].id)
    db.session.add(k)
    db.session.commit()
    from app.services import conversations
    conversations.add_user_message(business_id=k.business_id, customer_id=k.customer_id,
                                   text="Merhaba", conversation_id=k.id)
    db.session.commit()
    sayfa = giris("ayse").get(f"/b/isletme-a?c={k.id}").get_data(as_text=True)
    assert _dugmeler(sayfa) == []


def test_oneri_metni_kacislanir(kullanicilar, giris):
    _bilgi(kullanicilar, "<script>alert(1)</script>")
    sayfa = giris("ayse").get("/b/isletme-a").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in sayfa
    assert "&lt;script&gt;alert(1)&lt;/script&gt; hakkında" in sayfa


def test_arayuz_oneriyi_gonderir_ve_kaldirir():
    assert "[data-oneriler]" in JS and "self.gonder(dugme.textContent)" in JS
    assert "this.oneriler.remove()" in JS
