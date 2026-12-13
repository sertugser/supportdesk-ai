"""Araç çerçevesi: kayıt, şema doğrulama ve kimlik enjeksiyonu (SD-05/C)."""
import logging
from types import ModuleType, SimpleNamespace

import pytest

from app.agent.tools import registry
from app.agent.tools._result import ok
from app.extensions import db
from app.models import ALL_TOOLS, Business, Conversation, Order, Ticket, User


def _kullanici(ad, rol):
    kullanici = User(username=ad, password_hash="hash", role=rol)
    db.session.add(kullanici)
    return kullanici


@pytest.fixture
def veri(app):
    a = Business(owner=_kullanici("sahip_a", "owner"), name="A", slug="isletme-a")
    b = Business(owner=_kullanici("sahip_b", "owner"), name="B", slug="isletme-b")
    m1 = _kullanici("m1", "customer")
    db.session.add_all([a, b])
    db.session.commit()
    konusma = Conversation(business_id=a.id, customer_id=m1.id)
    db.session.add_all([
        konusma,
        Order(business_id=a.id, customer_id=m1.id, reference_code="A-0001", status="shipped"),
        Order(business_id=b.id, customer_id=m1.id, reference_code="B-0001", status="shipped"),
    ])
    db.session.commit()
    return {"a": a, "b": b, "m1": m1, "konusma": konusma}


def _calistir(veri, ad, args, isletme="a", **ek):
    return registry.execute(ad, args, business=veri[isletme], customer_id=veri["m1"].id,
                            conversation_id=veri["konusma"].id, **ek)


# --- Kayıt ve filtre -------------------------------------------------------

def test_kayitli_araclar_isletme_arac_adlarindan():
    assert set(registry.REGISTRY) <= set(ALL_TOOLS)
    assert {"get_order_status", "create_ticket"} <= set(registry.REGISTRY)


def test_tanim_llm_bicimindedir():
    spec = registry.REGISTRY["get_order_status"].spec()
    assert set(spec) == {"name", "description", "input_schema"}


def test_kapali_arac_modele_gosterilmez(veri):
    veri["a"].enabled_tools = ["create_ticket"]
    assert [s["name"] for s in registry.tool_specs(veri["a"])] == ["create_ticket"]
    veri["a"].enabled_tools = []
    assert registry.tool_specs(veri["a"]) == []


def test_kapali_arac_cagrilirsa_calismaz(veri):
    veri["a"].enabled_tools = ["create_ticket"]
    sonuc = _calistir(veri, "get_order_status", {"reference_code": "A-0001"})
    assert sonuc == {"ok": False, "data": None,
                     "message": "Bu işlem bu işletmede kullanılamıyor."}


def test_bilinmeyen_arac_hata_doner(veri):
    assert _calistir(veri, "drop_database", {})["ok"] is False


def test_semasinda_kimlik_alani_olan_arac_kaydedilemez():
    modul = ModuleType("kotu")
    modul.NAME, modul.DESCRIPTION, modul.run = "kotu", "", lambda *a, **k: ok({})
    modul.INPUT_SCHEMA = {"type": "object", "properties": {"business_id": {"type": "integer"}}}
    with pytest.raises(ValueError):
        registry._kayit([modul])


# --- Kimlik enjeksiyonu -----------------------------------------------------

def test_model_business_id_gonderse_de_baska_isletmeye_ulasamaz(veri, caplog):
    args = {"reference_code": "B-0001", "business_id": veri["b"].id,
            "customer_id": veri["m1"].id}
    with caplog.at_level(logging.WARNING):
        sonuc = _calistir(veri, "get_order_status", args)
    assert sonuc["ok"] is False and "bulamadım" in sonuc["message"]
    assert "kimlik alanı" in caplog.text
    # Aynı müşteri kendi işletmesinde (oturum) siparişini görür.
    assert _calistir(veri, "get_order_status", {"reference_code": "A-0001"})["ok"] is True


def test_araca_yalnizca_sema_alanlari_ve_sunucu_kimlikleri_gider(veri):
    gorulen = {}

    def run(args, **kimlikler):
        gorulen.update(args=args, kimlikler=kimlikler)
        return ok({"x": 1}, "tamam")

    defter = {"dene": registry.Tool("dene", "", {
        "type": "object", "properties": {"kod": {"type": "string"}}}, run)}
    veri["a"].enabled_tools = ["dene"]
    sonuc = _calistir(veri, "dene", {"kod": "1", "business_id": 999, "conversation_id": 5,
                                     "fazla": True}, registry=defter)
    assert sonuc == {"ok": True, "data": {"x": 1}, "message": "tamam"}
    assert gorulen["args"] == {"kod": "1"}
    assert gorulen["kimlikler"] == {"business_id": veri["a"].id, "customer_id": veri["m1"].id,
                                    "conversation_id": veri["konusma"].id}


def test_destek_kaydi_oturumdaki_konusmaya_acilir(veri):
    sonuc = _calistir(veri, "create_ticket", {"subject": "Kırık ürün", "summary": "x",
                                              "conversation_id": 999999})
    assert sonuc["ok"] is True
    kayit = db.session.query(Ticket).one()
    assert (kayit.business_id, kayit.conversation_id) == (veri["a"].id, veri["konusma"].id)


# --- Şema doğrulama ---------------------------------------------------------

SEMA = {
    "type": "object",
    "properties": {
        "ad": {"type": "string", "minLength": 1, "maxLength": 5},
        "adet": {"type": "integer", "minimum": 1, "maximum": 1000},
        "oran": {"type": "number"},
        "acil": {"type": "boolean"},
        "tur": {"type": "string", "enum": ["a", "b"]},
    },
    "required": ["ad", "adet"],
}


@pytest.mark.parametrize("args, beklenen", [
    ({"ad": "x", "adet": 3}, {"ad": "x", "adet": 3}),
    ({"ad": "x", "adet": 3.0, "oran": 1.5, "acil": False, "tur": "b"},
     {"ad": "x", "adet": 3, "oran": 1.5, "acil": False, "tur": "b"}),
    ({"ad": "x", "adet": 3, "bilinmeyen": 1, "oran": None}, {"ad": "x", "adet": 3}),
])
def test_gecerli_argumanlar_temizlenir(args, beklenen):
    assert registry.validate_args(SEMA, args) == (beklenen, [])


@pytest.mark.parametrize("args, hata", [
    ({"adet": 3}, "ad gerekli"),
    ({"ad": "x"}, "adet gerekli"),
    ({"ad": 5, "adet": 3}, "ad metin olmalı"),
    ({"ad": "", "adet": 3}, "ad boş olamaz"),
    ({"ad": "uzun ad", "adet": 3}, "ad en fazla 5 karakter"),
    ({"ad": "x", "adet": "3"}, "adet tam sayı olmalı"),
    ({"ad": "x", "adet": True}, "adet tam sayı olmalı"),
    ({"ad": "x", "adet": 2.5}, "adet tam sayı olmalı"),
    ({"ad": "x", "adet": 0}, "adet en az 1"),
    ({"ad": "x", "adet": 5000}, "adet en fazla 1000"),
    ({"ad": "x", "adet": 1, "oran": float("nan")}, "oran geçerli bir sayı"),
    ({"ad": "x", "adet": 1, "acil": "evet"}, "acil evet/hayır olmalı"),
    ({"ad": "x", "adet": 1, "tur": "c"}, "tur şunlardan biri"),
])
def test_gecersiz_argumanlar_hata_verir(args, hata):
    temiz, hatalar = registry.validate_args(SEMA, args)
    assert any(h.startswith(hata) for h in hatalar), hatalar
    assert len([h for h in hatalar if h.startswith(hata.split()[0] + " ")]) == 1


@pytest.mark.parametrize("args", [None, [], "metin", 5])
def test_nesne_olmayan_argumanlar_hata(args):
    assert registry.validate_args(SEMA, args) == ({}, ["argümanlar bir nesne olmalı"])


def test_semaya_uymayan_arguman_modele_hata_olarak_doner(veri):
    sonuc = _calistir(veri, "get_order_status", {"reference_code": 12345})
    assert sonuc == {"ok": False, "data": None,
                     "message": "Geçersiz argüman: reference_code metin olmalı."}
    sonuc = _calistir(veri, "create_ticket", "bozuk")
    assert sonuc["ok"] is False and "nesne olmalı" in sonuc["message"]
    assert db.session.query(Ticket).count() == 0


# --- Hata ve sonuç biçimi ---------------------------------------------------

def _tek_arac(run):
    return {"dene": registry.Tool("dene", "", {"type": "object", "properties": {}}, run)}


def test_aractaki_istisna_uygulamayi_dusurmez(veri, caplog):
    def run(args, **_):
        raise RuntimeError("iç ayrıntı")

    veri["a"].enabled_tools = ["dene"]
    sonuc = _calistir(veri, "dene", {}, registry=_tek_arac(run))
    assert sonuc["ok"] is False and sonuc["data"] is None
    assert "iç ayrıntı" not in sonuc["message"]
    assert "beklenmeyen hata" in caplog.text


def _arac_hata_kayitlari(caplog):
    return [k for k in caplog.records
            if k.levelno >= logging.ERROR and "Hata kategorisi arac" in k.getMessage()]


def test_arac_istisnasi_ayri_kategoriyle_loglanir(veri, caplog):
    """SD-12/C: LLM hataları "llm", araç hataları "arac" kategorisiyle ayrılır."""
    def run(args, **_):
        raise RuntimeError("iç ayrıntı")

    veri["a"].enabled_tools = ["dene"]
    with caplog.at_level(logging.ERROR):
        _calistir(veri, "dene", {}, registry=_tek_arac(run))
    [kayit] = _arac_hata_kayitlari(caplog)
    assert "dene" in kayit.getMessage() and "RuntimeError" in kayit.getMessage()
    assert "Hata kategorisi llm" not in caplog.text


def test_bicimsiz_sonuc_da_arac_kategorisiyle_loglanir(veri, caplog):
    veri["a"].enabled_tools = ["dene"]
    with caplog.at_level(logging.ERROR):
        _calistir(veri, "dene", {}, registry=_tek_arac(lambda args, **_: "metin"))
    assert len(_arac_hata_kayitlari(caplog)) == 1


def test_model_hatasi_arac_hatasi_sayilmaz(veri, caplog):
    """Geçersiz argüman ya da kapalı araç modelin hatasıdır, araç hatası değil."""
    with caplog.at_level(logging.WARNING):
        _calistir(veri, "get_order_status", {"reference_code": 5})
        _calistir(veri, "olmayan_arac", {})
    assert _arac_hata_kayitlari(caplog) == []


@pytest.mark.parametrize("donen", [None, "metin", {"ok": "evet"}, {"ok": True, "data": [1]}])
def test_bicimsiz_sonuc_hata_olur(veri, donen):
    veri["a"].enabled_tools = ["dene"]
    sonuc = _calistir(veri, "dene", {}, registry=_tek_arac(lambda args, **_: donen))
    assert sonuc["ok"] is False


def test_sonuc_tek_bicimli(veri):
    for sonuc in (_calistir(veri, "get_order_status", {"reference_code": "A-0001"}),
                  _calistir(veri, "get_order_status", {})):
        assert set(sonuc) == {"ok", "data", "message"}


def test_isletme_kimligi_nesneden_alinir():
    # İşletme nesnesi verilmezse çalışmaz: kimlik modelden gelemez.
    sahte = SimpleNamespace(id=1, enabled_tools=["get_order_status"])
    with pytest.raises(TypeError):
        registry.execute("get_order_status", {}, customer_id=1, conversation_id=1)
    assert registry.enabled_tools(sahte)[0].name == "get_order_status"
