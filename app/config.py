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


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    ANTHROPIC_API_KEY = ""
