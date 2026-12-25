"""Uygulama ayarları. Değerler ortam değişkenlerinden (.env) okunur."""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or None
    # Boşsa create_app() instance/supportdesk.db yolunu kullanır.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or None
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Hata mesajlarına ve log'a SQL parametreleri (şifre özeti, mesaj) yazılmasın.
    SQLALCHEMY_ENGINE_OPTIONS = {"hide_parameters": True}

    # Yapay zekâ sağlayıcısı (app/agent/llm.py): anthropic, gemini ya da openai.
    LLM_PROVIDER = (os.environ.get("LLM_PROVIDER") or "anthropic").strip().lower()
    # Boşsa sağlayıcının varsayılan modeli kullanılır (openai için zorunlu).
    MODEL_NAME = os.environ.get("MODEL_NAME", "").strip()
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    ANTHROPIC_BASE_URL = os.environ.get("ANTHROPIC_BASE_URL") or None
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    # openai: OpenRouter ya da OpenAI uyumlu kendi sunucunuz. Adres boşsa OpenRouter.
    LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
    LLM_BASE_URL = os.environ.get("LLM_BASE_URL") or None
    LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT") or 30)
    LLM_MAX_RETRIES = int(os.environ.get("LLM_MAX_RETRIES") or 2)
    # Token tasarrufu: cevap tavanı ve modele giden geçmiş mesaj sayısı.
    LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS") or 1024)
    LLM_HISTORY_LIMIT = int(os.environ.get("LLM_HISTORY_LIMIT") or 20)
    # Ajan döngüsü sınırları (SD-05/D): model çağrısı sayısı ve toplam süre (saniye).
    AGENT_MAX_TURNS = int(os.environ.get("AGENT_MAX_TURNS") or 5)
    AGENT_TIME_BUDGET_S = float(os.environ.get("AGENT_TIME_BUDGET_S") or 25)

    # Doluysa yalnızca bu alan adındaki e-postalarla kayıt olunabilir.
    IZIN_VERILEN_ALAN_ADI = os.environ.get("IZIN_VERILEN_ALAN_ADI", "").strip().lower()

    # Oturum güvenliği (SD-02/C). Çerez JavaScript'ten okunamaz, başka sitelerden
    # gelen POST isteklerinde gönderilmez. HTTPS'te SESSION_COOKIE_SECURE=1 yapın.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "") == "1"
    # "Beni hatırla" yok: oturum tarayıcı kapanınca biter. Kalıcı oturum
    # açılırsa (session.permanent) en fazla 8 saat sürer.
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    # CSRF belirteci oturum boyunca geçerli; sekme uzun açık kalınca form bozulmasın.
    WTF_CSRF_TIME_LIMIT = None

    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_HEADERS_ENABLED = True

    # Sınırlar (SD-12/B). Hız sınırı IP başına; giriş sayfasında yalnızca
    # başarısız denemeler sayılır.
    LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT") or "5 per minute;30 per hour"
    REGISTER_RATE_LIMIT = os.environ.get("REGISTER_RATE_LIMIT") or "10 per hour"
    # Müşteri başına günlük soru ve işletme başına günlük token (SD-04/B uygular).
    # Bir soru ortalama 6.000 token tutar: 3 milyon, işletme başına yaklaşık 500 sorudur.
    GUNLUK_MESAJ_LIMITI = int(os.environ.get("GUNLUK_MESAJ_LIMITI") or 500)
    GUNLUK_TOKEN_LIMITI = int(os.environ.get("GUNLUK_TOKEN_LIMITI") or 3_000_000)
    TOKEN_UYARI_ORANI = float(os.environ.get("TOKEN_UYARI_ORANI") or 0.8)
    # Sohbet uç noktası (SD-04/B): kullanıcı başına hız ve mesaj uzunluğu.
    CHAT_RATE_LIMIT = os.environ.get("CHAT_RATE_LIMIT") or "30 per minute"
    # Dış API (docs/api.md): anahtar başına hız ve günlük istek; token kotası sohbetle ortaktır.
    API_RATE_LIMIT = os.environ.get("API_RATE_LIMIT") or "30 per minute"
    API_GUNLUK_ISTEK_LIMITI = int(os.environ.get("API_GUNLUK_ISTEK_LIMITI") or 200)
    MESAJ_UZUNLUK = int(os.environ.get("MESAJ_UZUNLUK") or 1000)


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    # Geliştiricinin .env'indeki sağlayıcı ve anahtarlar testlere karışmasın.
    LLM_PROVIDER = "anthropic"
    MODEL_NAME = ""
    ANTHROPIC_API_KEY = ""
    ANTHROPIC_BASE_URL = None
    GEMINI_API_KEY = ""
    LLM_API_KEY = ""
    LLM_BASE_URL = None
