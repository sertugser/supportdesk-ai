"""İşletme oluşturma ve temel ayarlar (SD-02/D)."""
import pytest
from flask import g

from app.extensions import db
from app.models import Business
from app.services import tenants
from app.services.accounts import create_user

SIFRE = "Parola123!"
GECERLI = {"name": "Kırtasiye Dünyası", "description": "Okul ve ofis", "slug": "kirtasiye-dunyasi"}


@pytest.fixture
def veri(app):
    def temiz_baslat():  # testte açık kalan bağlam önceki kullanıcıyı taşımasın
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    create_user("yeni_sahip", SIFRE, "owner")
    create_user("musteri", SIFRE, "customer")
    eski = create_user("eski_sahip", SIFRE, "owner")
    db.session.add(Business(owner=eski, name="Eski", slug="eski-isletme"))
    db.session.commit()


def _giris(app, ad="yeni_sahip"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


def test_yeni_sahip_isletmesini_olusturur_ve_adresini_gorur(app, veri):
    client = _giris(app)
    cevap = client.post("/owner/business/new", data=GECERLI)
    assert cevap.status_code == 302 and cevap.headers["Location"].endswith("/owner/settings")
    isletme = tenants.get_business_by_slug("kirtasiye-dunyasi")
    assert (isletme.name, isletme.owner.username) == ("Kırtasiye Dünyası", "yeni_sahip")
    assert "/b/kirtasiye-dunyasi" in client.get("/owner/settings").get_data(as_text=True)
    assert "/b/kirtasiye-dunyasi" in client.get("/me").get_data(as_text=True)
    assert client.get("/owner/products").status_code == 200


def test_slug_buyuk_harf_ve_bosluk_normalize_edilir(app, veri):
    _giris(app).post("/owner/business/new", data={**GECERLI, "slug": "  Kirtasiye-Dunyasi "})
    assert tenants.get_business_by_slug("kirtasiye-dunyasi") is not None


@pytest.mark.parametrize("slug", ["admin", "api", "owner", "ab", "a" * 51, "kırtasiye",
                                  "-bas", "son-", "cift--tire", "alt_cizgi", "nokta.lı",
                                  "eski-isletme"])
def test_gecersiz_ya_da_alinmis_slug_reddedilir(app, veri, slug):
    cevap = _giris(app).post("/owner/business/new", data={**GECERLI, "slug": slug})
    assert cevap.status_code == 200
    assert "is-invalid" in cevap.get_data(as_text=True)
    assert db.session.query(Business).count() == 1


def test_bir_sahip_bir_isletme(app, veri):
    client = _giris(app, "eski_sahip")
    cevap = client.get("/owner/business/new")
    assert cevap.status_code == 302 and cevap.headers["Location"].endswith("/owner/settings")
    client.post("/owner/business/new", data=GECERLI)
    assert db.session.query(Business).count() == 1
    sahip = db.session.query(Business).one().owner
    with pytest.raises(tenants.IsletmeHatasi):
        tenants.create_business(sahip, "İkinci", "ikinci-isletme")


def test_musteri_isletme_olusturamaz(app, veri):
    client = _giris(app, "musteri")
    assert client.get("/owner/business/new").status_code == 403
    assert client.post("/owner/business/new", data=GECERLI).status_code == 403
    assert client.get("/owner/settings").status_code == 403
    assert db.session.query(Business).count() == 1


def test_ayarlar_duzenlenir(app, veri):
    client = _giris(app, "eski_sahip")
    sayfa = client.get("/owner/settings").get_data(as_text=True)
    assert 'value="eski-isletme"' in sayfa
    cevap = client.post("/owner/settings", data={**GECERLI, "slug": "yeni-adres"})
    assert cevap.status_code == 302
    isletme = db.session.query(Business).one()
    assert (isletme.name, isletme.slug, isletme.description) == (
        "Kırtasiye Dünyası", "yeni-adres", "Okul ve ofis")


def test_ayarlarda_baskasinin_slugi_alinamaz(app, veri):
    _giris(app).post("/owner/business/new", data=GECERLI)
    cevap = _giris(app, "eski_sahip").post("/owner/settings",
                                           data={**GECERLI, "slug": "kirtasiye-dunyasi"})
    assert cevap.status_code == 200
    assert "başka bir işletme tarafından kullanılıyor" in cevap.get_data(as_text=True)
    assert tenants.get_business_by_slug("eski-isletme") is not None


def test_isletmesiz_sahip_ayarlardan_olusturmaya_yonlenir(app, veri):
    cevap = _giris(app).get("/owner/settings")
    assert cevap.status_code == 302 and cevap.headers["Location"].endswith("/owner/business/new")


def test_girissiz_kullanici_girise_yonlenir(app, veri):
    cevap = app.test_client().get("/owner/business/new")
    assert cevap.status_code == 302 and "/login" in cevap.headers["Location"]
