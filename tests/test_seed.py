"""Demo verisi testleri (SD-03/C): scripts/seed.py"""
import re
from datetime import date, datetime
from pathlib import Path

import pytest

from app.agent.tools import estimate_price, search_knowledge
from app.extensions import db
from app.models import Business, EvalRun, KnowledgeEntry, Order, PricingRule, Product, User
from app.services import orders
from app.services.accounts import authenticate, create_user
from scripts import seed as seed_modulu
from scripts.seed import DEMO_SIFRE, ISLETMELER, MUSTERILER, OLCUM_DOSYASI, SeedHatasi, seed

KOK = Path(__file__).resolve().parents[1]
BUGUN = date(2026, 12, 15)
SIMDI = datetime(2026, 12, 15, 10, 0)


@pytest.fixture
def kurulu(app):
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    return {i.slug: i for i in db.session.query(Business).all()}


def _id(kurulu, slug):
    return kurulu[slug].id


def _kullanici(ad):
    return db.session.query(User).filter_by(username=ad).one()


def test_isletmeler_ve_demo_hesaplari_kurulur(kurulu):
    assert set(kurulu) == {"printlab-3d", "kagit-kosesi", "renk-atolyesi"}
    assert {u.username: u.role for u in db.session.query(User)} == {
        "printlab": "owner", "kagitkosesi": "owner", "renkatolyesi": "owner",
        **{ad: "customer" for ad in MUSTERILER},
    }
    assert kurulu["printlab-3d"].owner.username == "printlab"
    assert kurulu["kagit-kosesi"].owner.username == "kagitkosesi"


@pytest.mark.parametrize("ad", ["printlab", "kagitkosesi", "renkatolyesi", *MUSTERILER])
def test_demo_hesaplariyla_giris_yapilir(kurulu, ad):
    assert authenticate(ad, DEMO_SIFRE) is not None


def test_siparisler_tum_durumlari_kapsar(kurulu):
    durumlar = {s.status for s in db.session.query(Order)}
    assert {"preparing", "printing", "shipped", "delivered", "cancelled"} <= durumlar
    assert db.session.query(Order).filter_by(business_id=_id(kurulu, "printlab-3d")).count() == 5
    assert db.session.query(Order).filter_by(business_id=_id(kurulu, "kagit-kosesi")).count() == 4


def test_durum_gecmisi_akis_sirasiyla_dolar(kurulu):
    siparis = orders.get_customer_order(business_id=_id(kurulu, "printlab-3d"),
                                        customer_id=_kullanici("ayse").id,
                                        reference_code="PL-2612-0003")
    assert siparis.status == "delivered"
    assert [a.status for a in siparis.status_history] == [
        "preparing", "printing", "shipped", "delivered"]


def test_tahmini_teslim_kurulum_gunune_gore(kurulu):
    siparis = orders.get_customer_order(business_id=_id(kurulu, "printlab-3d"),
                                        customer_id=_kullanici("ayse").id,
                                        reference_code="PL-2612-0001")
    assert siparis.estimated_delivery == date(2026, 12, 18)


def test_isletmelerin_verisi_birbirinden_ayri(kurulu):
    for model in (Product, PricingRule, KnowledgeEntry, Order):
        sayilar = {slug: db.session.query(model).filter_by(business_id=i.id).count()
                   for slug, i in kurulu.items()}
        assert all(sayilar.values()), model.__tablename__
    pl_urunleri = {u.name for u in db.session.query(Product).filter_by(
        business_id=_id(kurulu, "printlab-3d"))}
    kk_urunleri = {u.name for u in db.session.query(Product).filter_by(
        business_id=_id(kurulu, "kagit-kosesi"))}
    assert not pl_urunleri & kk_urunleri


def test_ayni_kod_baska_isletmede_baskasinin_siparisi(kurulu):
    ayse = _kullanici("ayse").id
    kendi = orders.get_customer_order(business_id=_id(kurulu, "kagit-kosesi"),
                                      customer_id=ayse, reference_code="PL-2612-0002")
    assert kendi is not None and kendi.status == "printing"
    assert orders.get_customer_order(business_id=_id(kurulu, "printlab-3d"),
                                     customer_id=ayse, reference_code="PL-2612-0002") is None


def test_pla_baski_fiyati_elle_hesaplananla_ayni(kurulu):
    # 50 TL + 120 g x 1,50 TL + 3 saat x 25 TL = 305 TL (docs/demo-accounts.md)
    sonuc = estimate_price.run({"rule": "PLA baskı", "values": {"gram": 120, "saat": 3}},
                               business_id=_id(kurulu, "printlab-3d"))
    assert sonuc["ok"], sonuc
    assert sonuc["data"]["estimated_total"] == "305,00 TL"


def test_asgari_tutar_uygulanir(kurulu):
    sonuc = estimate_price.run({"rule": "PETG baskı", "values": {"gram": 10, "saat": 1}},
                               business_id=_id(kurulu, "printlab-3d"))
    assert sonuc["data"]["estimated_total"] == "120,00 TL"


def test_renkli_baski_sayfa_basi(kurulu):
    sonuc = estimate_price.run({"rule": "Renkli baskı", "values": {"sayfa": 200}},
                               business_id=_id(kurulu, "kagit-kosesi"))
    assert sonuc["data"]["estimated_total"] == "800,00 TL"


def test_baska_isletmenin_kurali_kullanilmaz(kurulu):
    sonuc = estimate_price.run({"rule": "PLA baskı", "values": {"gram": 120, "saat": 3}},
                               business_id=_id(kurulu, "kagit-kosesi"))
    assert "estimated_total" not in (sonuc["data"] or {})


def test_teslim_suresi_sorusu_dogru_bilgiyi_bulur(kurulu):
    sonuc = search_knowledge.run({"query": "Teslim süresi ne kadar?"},
                                 business_id=_id(kurulu, "printlab-3d"))
    assert sonuc["data"]["found"]
    assert sonuc["data"]["results"][0]["title"] == "Teslim süresi"


def test_reset_tekrar_calistirilabilir(kurulu):
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    assert db.session.query(Business).count() == 3
    assert db.session.query(User).count() == 11
    assert db.session.query(Order).count() == 39


def test_reset_olmadan_veri_silinmez(kurulu):
    with pytest.raises(SeedHatasi):
        seed(reset=False)
    assert db.session.query(User).count() == 11


# --- Renk Atölyesi: bol verili işletme ---

@pytest.mark.parametrize("soru,baslik", [
    ("kapıda ödeme", "Ödeme yöntemleri"),
    ("yurt dışına kargo", "Yurt dışına gönderim"),
    ("tişört beden seçenekleri", "Tişört bedenleri ve kumaş"),
    ("sihirli kupa mikrodalga", "Kupa yıkama ve bakım"),
    ("telifli görsel baskı", "Telifli görseller, karakterler ve takım logoları"),
    ("otopark", "Adres, otopark ve ulaşım"),
])
def test_cok_kayit_arasindan_dogru_bilgi_bulunur(kurulu, soru, baslik):
    sonuc = search_knowledge.run({"query": soru}, business_id=_id(kurulu, "renk-atolyesi"))
    assert baslik in [r["title"] for r in sonuc["data"]["results"]]


@pytest.mark.parametrize("ad,adet,tutar", [
    ("Kupa baskı", 5, "900,00 TL"),              # 5 x 180
    ("Tişört baskı", 3, "1.060,00 TL"),          # 100 + 3 x 320
    ("Davetiye", 100, "1.150,00 TL"),            # 250 + 100 x 9
    ("Rozet", 5, "240,00 TL"),                   # asgari tutar
    ("Fotoğraf baskı 10x15", 40, "240,00 TL"),   # 40 x 6
    ("Kanvas Tablo 50x70", 2, "1.500,00 TL"),    # katalog ürünü
])
def test_renk_atolyesi_fiyatlari(kurulu, ad, adet, tutar):
    sonuc = estimate_price.run({"rule": ad, "values": {"adet": adet}},
                               business_id=_id(kurulu, "renk-atolyesi"))
    assert sonuc["data"]["estimated_total"] == tutar


# --- --ekle: silmeden eksik işletmeyi kurar ---

def test_ekle_eksik_isletmeyi_kurar_eskiye_dokunmaz(app, monkeypatch):
    monkeypatch.setattr(seed_modulu, "ISLETMELER", ISLETMELER[:2])
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    printlab = db.session.query(Business).filter_by(slug="printlab-3d").one()
    printlab.description = "Sahibinin yazdığı açıklama"
    db.session.commit()
    monkeypatch.setattr(seed_modulu, "ISLETMELER", ISLETMELER)

    ozet = seed(ekle=True, bugun=BUGUN, simdi=SIMDI)

    assert [i["slug"] for i in ozet["businesses"]] == ["renk-atolyesi"]
    assert db.session.query(Business).count() == 3
    assert db.session.query(Order).count() == 39
    assert db.session.query(EvalRun).count() == 1
    assert printlab.description == "Sahibinin yazdığı açıklama"
    assert seed(ekle=True)["businesses"] == []  # ikinci kez çalışınca bir şey eklemez
    assert db.session.query(Order).count() == 39


def test_ekle_baska_rolle_alinmis_kullanici_adinda_durur(app, monkeypatch):
    monkeypatch.setattr(seed_modulu, "ISLETMELER", ISLETMELER[:2])
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    db.session.query(User).filter_by(username="renkatolyesi").delete()
    create_user("renkatolyesi", "baska-sifre", "customer")
    monkeypatch.setattr(seed_modulu, "ISLETMELER", ISLETMELER)
    with pytest.raises(SeedHatasi, match="renkatolyesi"):
        seed(ekle=True)
    assert db.session.query(Business).count() == 2


def test_reset_ve_ekle_birlikte_kullanilmaz(kurulu):
    with pytest.raises(SeedHatasi):
        seed(reset=True, ekle=True)
    assert db.session.query(Order).count() == 39


def test_demo_hesaplari_dokumani_guncel():
    metin = (KOK / "docs" / "demo-accounts.md").read_text(encoding="utf-8")
    assert f"`{DEMO_SIFRE}`" in metin
    for ad in [*MUSTERILER, *(i["owner"] for i in ISLETMELER)]:
        assert re.search(rf"`{ad}`", metin), ad
    for isletme in ISLETMELER:
        assert f"`/b/{isletme['slug']}`" in metin


# --- ölçüm kaydı (README'nin kaynak gösterdiği değerlendirme) ---

def test_seed_olcum_kaydini_readme_dosyasindan_yukler(kurulu):
    import json
    dosya = json.loads(OLCUM_DOSYASI.read_text(encoding="utf-8"))
    kayit = db.session.query(EvalRun).one()
    assert OLCUM_DOSYASI == KOK / "eval" / "results" / "20261216-141654.json"
    assert kayit.summary == dosya["summary"] and kayit.results == dosya["results"]
    assert (kayit.model_name, kayit.prompt_version) == (dosya["model_name"], dosya["prompt_version"])
    assert (kayit.case_count, kayit.repeats) == (dosya["summary"]["cases"], dosya["summary"]["repeats"])
    assert kayit.started_at == datetime(2026, 12, 16, 14, 16, 54)
    assert kayit.finished_at == datetime(2026, 12, 16, 14, 34, 22)


def test_seed_yeniden_kurulunca_tek_olcum_kaydi(kurulu):
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    assert db.session.query(EvalRun).count() == 1


def test_seed_olcum_dosyasi_yoksa_atlanir(app, monkeypatch, tmp_path):
    monkeypatch.setattr(seed_modulu, "OLCUM_DOSYASI", tmp_path / "yok.json")
    seed(reset=True, bugun=BUGUN, simdi=SIMDI)
    assert db.session.query(EvalRun).count() == 0
    assert db.session.query(Business).count() == 3
