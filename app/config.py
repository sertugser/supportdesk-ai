"""Uygulama ayarları. Değerler ortam değişkenlerinden (.env) okunur."""
import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or None
    # Boşsa create_app() instance/supportdesk.db yolunu kullanır.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or None
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Hata mesajlarına ve log'a SQL parametreleri (şifre özeti, mesaj) yazılmasın.
    SQLALCHEMY_ENGINE_OPTIONS = {"hide_parameters": True}

    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    MODEL_NAME = os.environ.get("MODEL_NAME") or "claude-haiku-5-5"

    # Doluysa yalnızca bu alan adındaki e-postalarla kayıt olunabilir.
    IZIN_VERILEN_ALAN_ADI = os.environ.get("IZIN_VERILEN_ALAN_ADI", "").strip().lower()

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_HEADERS_ENABLED = True

    # Sınırlar (SD-12/B). Hız sınırı IP başına; giriş sayfasında yalnızca
    # başarısız denemeler sayılır.
    LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT") or "5 per minute;30 per hour"
    REGISTER_RATE_LIMIT = os.environ.get("REGISTER_RATE_LIMIT") or "10 per hour"
    # Müşteri başına günlük soru ve işletme başına günlük token (SD-04/B uygular).
    GUNLUK_MESAJ_LIMITI = int(os.environ.get("GUNLUK_MESAJ_LIMITI") or 50)
    GUNLUK_TOKEN_LIMITI = int(os.environ.get("GUNLUK_TOKEN_LIMITI") or 200_000)
    TOKEN_UYARI_ORANI = float(os.environ.get("TOKEN_UYARI_ORANI") or 0.8)


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    ANTHROPIC_API_KEY = ""
