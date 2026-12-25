"""Merkezi hata yönetimi (SD-12/C).

Kullanıcıya sade bir mesaj gider, ayrıntı log'a yazılır. /api/ altındaki
istekler {"ok": false, "error": {"code", "message"}} biçiminde JSON alır.

Log'a istek gövdesi ve sorgu dizesi yazılmaz; anahtarlar maskelenir. SQL
parametreleri SQLALCHEMY_ENGINE_OPTIONS["hide_parameters"] ile gizlenir.

LLM ve araç hatalarının ayrı kategorisi SD-05/A ile eklenecek.
"""
import re
import traceback

from flask import current_app, jsonify, request
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

MESAJLAR = {
    400: "İstek anlaşılamadı.",
    401: "Devam etmek için giriş yapın.",
    403: "Bu sayfaya erişim yetkiniz yok.",
    404: "Sayfa bulunamadı.",
    405: "Bu istek yöntemi desteklenmiyor.",
    413: "Gönderilen veri çok büyük.",
    429: "Çok fazla deneme yaptınız. Lütfen biraz bekleyip tekrar deneyin.",
    503: "Hizmet şu an kullanılamıyor.",
    500: "Beklenmeyen bir hata oluştu. Lütfen biraz sonra tekrar deneyin.",
}
_GENEL = "İstek işlenemedi."
_CSRF = "Oturum doğrulaması başarısız. Sayfayı yenileyip tekrar deneyin."
# Anthropic ve OpenRouter (sk-...), Google (AIza...) ve kendi API anahtarımız (sda_...).
_ANAHTAR = re.compile(r"sk-(?:ant|or)-[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]{20,}|sda_[A-Za-z0-9_-]{20,}")
_GIZLI_AYARLAR = ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "LLM_API_KEY", "SECRET_KEY")
_MASKE = "[gizlendi]"


def gizle(metin):
    """Metindeki API anahtarı ve gizli ayar değerlerini maskeler."""
    for ad in _GIZLI_AYARLAR:
        deger = current_app.config.get(ad)
        if deger and len(deger) >= 8:  # "ollama" gibi yer tutucular logu bozmasın
            metin = metin.replace(deger, _MASKE)
    return _ANAHTAR.sub(_MASKE, metin)


def _yanit(kod, mesaj, basliklar=()):
    if request.path.startswith("/api/"):
        cevap = jsonify(ok=False, error={"code": kod, "message": mesaj})
    else:
        # Bağlam işleyicileri (current_user) veritabanına gider; hata anında
        # yeniden patlamasın diye şablon doğrudan Jinja ile çizilir.
        sablon = current_app.jinja_env.get_template("errors/hata.html")
        cevap = current_app.response_class(sablon.render(kod=kod, mesaj=mesaj),
                                           mimetype="text/html")
    cevap.status_code = kod
    for ad, deger in basliklar:
        if ad.lower() != "content-type":
            cevap.headers[ad] = deger
    return cevap


def api_error(kod, mesaj):
    """API görünümleri için tek biçimli hata cevabı."""
    return _yanit(kod, mesaj)


def register_error_handlers(app):
    @app.errorhandler(HTTPException)
    def _http_hatasi(hata):
        if hata.code is None or hata.code < 400:  # yönlendirmeler
            return hata
        mesaj = _CSRF if isinstance(hata, CSRFError) else MESAJLAR.get(hata.code, _GENEL)
        return _yanit(hata.code, mesaj, hata.get_headers())

    @app.errorhandler(Exception)
    def _beklenmeyen_hata(hata):
        if app.debug:  # geliştirmede Werkzeug hata ayıklayıcısı görünsün
            raise hata
        ayrinti = "".join(traceback.format_exception(type(hata), hata, hata.__traceback__))
        app.logger.error("Beklenmeyen hata: %s %r\n%s",
                         request.method, request.path, gizle(ayrinti))
        return _yanit(500, MESAJLAR[500])
