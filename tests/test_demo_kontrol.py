"""Demo öncesi kontrol betiği (SD-16/B). Gerçek API çağrılmaz; model sahtedir."""
from datetime import date, datetime

from app.agent import llm
from scripts.demo_kontrol import kontrol_et
from scripts.seed import seed
from tests.sahte_llm import cevap

TAM = {"SECRET_KEY": "gercek-anahtar"}


def _sonuclar(app, **kw):
    return {s.ad: s for s in kontrol_et(app, ortam=kw.pop("ortam", TAM), **kw)}


def _kur(app):
    bugun = date.today()
    seed(reset=True, bugun=bugun, simdi=datetime(bugun.year, bugun.month, bugun.day, 10))


def test_bos_veritabaninda_seed_eksik_gorunur(app):
    app.config["ANTHROPIC_API_KEY"] = "sk-ant-x"
    s = _sonuclar(app)
    assert not s["Demo işletmeleri"].gecti and "printlab-3d" in s["Demo işletmeleri"].ayrinti
    assert not s["Demo hesapları"].gecti


def test_seed_ve_anahtar_varken_hepsi_gecer(app):
    app.config["ANTHROPIC_API_KEY"] = "sk-ant-x"
    _kur(app)
    sonuclar = kontrol_et(app, ortam=TAM)
    assert all(s.gecti for s in sonuclar), [(s.ad, s.ayrinti) for s in sonuclar if not s.gecti]


def test_secret_key_yoksa_uyarir(app):
    s = _sonuclar(app, ortam={})
    assert not s["SECRET_KEY .env'de"].gecti and "oturumlar düşer" in s["SECRET_KEY .env'de"].ayrinti


def test_saglayicinin_anahtari_yoksa_uyarir(app):
    app.config.update(LLM_PROVIDER="gemini", GEMINI_API_KEY="")
    s = _sonuclar(app)
    assert not s["Yapay zekâ anahtarı"].gecti and "GEMINI_API_KEY" in s["Yapay zekâ anahtarı"].ayrinti


def test_eski_aydaki_seed_uyari_verir(app):
    app.config["ANTHROPIC_API_KEY"] = "sk-ant-x"
    seed(reset=True, bugun=date(2020, 1, 15), simdi=datetime(2020, 1, 15, 10))
    s = _sonuclar(app)
    assert not s["Sipariş kodlarının ayı"].gecti and "yeniden kurun" in s["Sipariş kodlarının ayı"].ayrinti


def test_canli_kontrol_sahte_modelle(app, sahte_llm):
    app.config["ANTHROPIC_API_KEY"] = "sk-ant-x"
    sahte_llm(cevap("tamam"))
    s = _sonuclar(app, canli=True)
    assert s["Canlı model çağrısı"].gecti and "'tamam'" in s["Canlı model çağrısı"].ayrinti


def test_canli_kontrol_kota_hatasini_anlasilir_yazar(app, sahte_llm):
    app.config["ANTHROPIC_API_KEY"] = "sk-ant-x"
    sahte_llm(llm.LLMQuotaError("kota"))
    s = _sonuclar(app, canli=True)
    assert not s["Canlı model çağrısı"].gecti and "LLMQuotaError" in s["Canlı model çağrısı"].ayrinti


def test_anahtar_yoksa_canli_kontrol_atlanir(app):
    app.config["ANTHROPIC_API_KEY"] = ""
    s = _sonuclar(app, canli=True)
    assert "atlandı" in s["Canlı model çağrısı"].ayrinti
