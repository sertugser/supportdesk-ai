"""Dış siteler için API: POST /api/v1/ask (belge: docs/api.md)

İstek:  Authorization: Bearer sda_...   {"message": "Teslim süresi ne kadar?"}
Cevap:  {"ok": true, "data": {"answer", "tools_used"}}
Hata:   {"ok": false, "error": {"code", "message"}}

İşletme yalnızca anahtardan gelir; adres, gövde ve oturum çerezi okunmaz. Kimlik çerezde
olmadığı için CSRF belirteci istenmez. CORS başlığı bilerek yok: anahtar gizlidir, istek
tarayıcıdan değil sitenin sunucusundan gelmelidir.
"""
from flask import Blueprint, current_app, jsonify, request
from flask_limiter.util import get_remote_address

from ..agent import llm, public
from ..errors import api_error
from ..extensions import csrf, db, limiter
from ..models import Business
from ..services import api_keys, usage

bp = Blueprint("public_api", __name__)
csrf.exempt(bp)

_ANAHTAR = "Geçerli bir API anahtarı gerekli."
_GECERSIZ = "Gövde {\"message\": \"...\"} biçiminde JSON olmalı."
_UZUN = "Mesaj en fazla {} karakter olabilir."
_GUNLUK = "Bu API anahtarının günlük istek hakkı doldu."
_KOTA = "Bu işletmenin günlük yapay zekâ kotası doldu."


def _anahtar():
    """İstekteki etkin anahtarın kaydı; yoksa None."""
    yetki = request.authorization
    if yetki is None or yetki.type != "bearer":
        return None
    return api_keys.authenticate(yetki.token)


def _sinir_anahtari():
    # Geçersiz anahtarda IP: her denemede yeni anahtar uydurmak yeni hak vermesin.
    anahtar = _anahtar()
    return f"apikey:{anahtar.id}" if anahtar else get_remote_address()


@bp.post("/api/v1/ask")
@limiter.limit(lambda: current_app.config["API_RATE_LIMIT"], key_func=_sinir_anahtari)
def ask():
    anahtar = _anahtar()
    if anahtar is None:
        yanit = api_error(401, _ANAHTAR)
        yanit.headers["WWW-Authenticate"] = "Bearer"
        return yanit
    ayar = current_app.config
    govde = request.get_json(silent=True)
    mesaj = govde.get("message") if isinstance(govde, dict) else None
    if not isinstance(mesaj, str) or not mesaj.strip():
        return api_error(400, _GECERSIZ)
    mesaj = mesaj.strip()
    if len(mesaj) > ayar["MESAJ_UZUNLUK"]:
        return api_error(400, _UZUN.format(ayar["MESAJ_UZUNLUK"]))

    isletme_id = anahtar.business_id
    token = usage.token_usage_today(business_id=isletme_id, limit=ayar["GUNLUK_TOKEN_LIMITI"],
                                    warn_ratio=ayar["TOKEN_UYARI_ORANI"])
    if token["exceeded"]:
        return api_error(429, _KOTA)
    istek = api_keys.start_request(business_id=isletme_id, key_id=anahtar.id,
                                   daily_limit=ayar["API_GUNLUK_ISTEK_LIMITI"])
    if istek is None:
        return api_error(429, _GUNLUK)
    istek_id = istek.id

    def token_yaz(cevap):
        api_keys.add_tokens(business_id=isletme_id, request_id=istek_id,
                            input_tokens=cevap.input_tokens, output_tokens=cevap.output_tokens)

    try:
        cevap, araclar = public.answer_question(db.session.get(Business, isletme_id), mesaj,
                                                on_response=token_yaz)
    except llm.LLMError as hata:
        db.session.rollback()
        current_app.logger.error("Hata kategorisi llm: %s: %s", type(hata).__name__, hata)
        return api_error(503, hata.user_message)
    return jsonify(ok=True, data={"answer": cevap, "tools_used": araclar})
