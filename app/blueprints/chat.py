"""Sohbet API'si (SD-04/B): POST /api/b/<slug>/chat

İstek:  {"message": "...", "conversation_id": 12?}  + X-CSRFToken başlığı
Cevap:  {"ok": true, "data": {"conversation_id", "message_id", "answer", "tools_used", "cards", "steps"}}
        message_id: cevabın kimliği; olumlu/olumsuz oy için POST /api/b/<slug>/feedback (SD-11/C)
        cards: bu turda araçtan gelen gerçek veri (services/chat_cards.py)
        steps: bu turda çalışan araç adımları (araç, izinli argümanlar, özet, başarı, süre)
Hata:   {"ok": false, "error": {"code", "message"}}

Onay: POST /api/b/<slug>/confirm {"draft_id": 34} kartlardaki sipariş/iptal düğmesidir;
modeli çağırmaz (services/chat_orders.py), cevabı sohbetinkiyle aynı biçimdedir.

Ajan sözleşmesi (SD-05/D):
    run_agent(business, customer, conversation, message) -> (cevap, kullanılan_araçlar)
app/agent/loop.py içindeki run_agent kendiliğinden kullanılır. Müşteri mesajı
ajan çağrılmadan önce kaydedilir (conversations.history bunu da döndürür);
asistan ve araç adımlarını messages tablosuna ajan yazar.
"""
import importlib

from flask import Blueprint, current_app, jsonify, request
from flask_limiter.util import get_remote_address
from flask_login import current_user

from ..agent import llm
from ..errors import MESAJLAR, api_error
from ..extensions import db, limiter
from ..services import chat_cards, chat_orders, conversations, feedback, tenants, usage

bp = Blueprint("chat", __name__)

_BOS = "Lütfen bir mesaj yazın."
_UZUN = "Mesajınız çok uzun; en fazla {} karakter yazabilirsiniz."
_GECERSIZ = "İstek biçimi geçersiz."
_KONUSMA_YOK = "Konuşma bulunamadı."
_CEVAP_YOK = "Cevap bulunamadı."
_GUNLUK = "Günlük soru hakkınız doldu. Yarın tekrar deneyebilirsiniz."
_KOTA = "Bu işletmenin günlük yapay zekâ kotası doldu. Lütfen yarın tekrar deneyin."
_EN_BUYUK_ID = 2**63 - 1


def _ajan():
    """run_agent fonksiyonu; henüz yazılmadıysa None. Testler extensions ile takar."""
    if "run_agent" in current_app.extensions:
        return current_app.extensions["run_agent"]
    try:
        return importlib.import_module("app.agent.loop").run_agent
    except ModuleNotFoundError as hata:
        if hata.name != "app.agent.loop":
            raise
        return None


def _kullanici_anahtari():
    return f"user:{current_user.get_id()}" if current_user.is_authenticated else get_remote_address()


def _girdi():
    """(mesaj, conversation_id, hata_metni)"""
    govde = request.get_json(silent=True)
    if not isinstance(govde, dict):
        return None, None, _GECERSIZ
    mesaj, kimlik = govde.get("message"), govde.get("conversation_id")
    if not isinstance(mesaj, str) or not mesaj.strip():
        return None, None, _BOS
    mesaj = mesaj.strip()
    sinir = current_app.config["MESAJ_UZUNLUK"]
    if len(mesaj) > sinir:
        return None, None, _UZUN.format(sinir)
    if kimlik is not None and (type(kimlik) is not int or not 0 < kimlik <= _EN_BUYUK_ID):
        return None, None, _GECERSIZ
    return mesaj, kimlik, None


@bp.post("/api/b/<slug>/chat")
@limiter.limit(lambda: current_app.config["CHAT_RATE_LIMIT"], key_func=_kullanici_anahtari)
def chat(slug):
    if not current_user.is_authenticated:
        return api_error(401, MESAJLAR[401])
    if not current_user.is_customer:
        return api_error(403, MESAJLAR[403])
    isletme = tenants.get_business_by_slug(slug)
    if isletme is None:
        return api_error(404, MESAJLAR[404])
    mesaj, konusma_id, sorun = _girdi()
    if sorun:
        return api_error(400, sorun)
    ajan = _ajan()
    if ajan is None:
        return api_error(503, llm.LLMError.user_message)

    ayar = current_app.config
    if usage.message_limit_reached(business_id=isletme.id, customer_id=current_user.id,
                                   limit=ayar["GUNLUK_MESAJ_LIMITI"]):
        return api_error(429, _GUNLUK)
    token = usage.token_usage_today(business_id=isletme.id, limit=ayar["GUNLUK_TOKEN_LIMITI"],
                                    warn_ratio=ayar["TOKEN_UYARI_ORANI"])
    if token["exceeded"]:
        return api_error(429, _KOTA)
    if token["warning"]:
        current_app.logger.warning("İşletme %s günlük token eşiğinde: %d/%d",
                                   isletme.id, token["used"], token["limit"])

    konusma = conversations.add_user_message(
        business_id=isletme.id, customer_id=current_user.id, text=mesaj,
        conversation_id=konusma_id)
    if konusma is None:
        return api_error(404, _KONUSMA_YOK)
    try:
        cevap, araclar = ajan(isletme, current_user._get_current_object(), konusma, mesaj)
    except llm.LLMError as hata:
        db.session.rollback()
        # Sağlayıcının hata metni anahtar içermez; mesaj içeriği log'a yazılmaz.
        current_app.logger.error("Hata kategorisi llm: %s: %s", type(hata).__name__, hata)
        return api_error(503, hata.user_message)
    db.session.commit()
    return _cevapla(isletme, konusma, cevap, araclar)


def _cevapla(isletme, konusma, cevap, araclar):
    cevap_id = feedback.latest_answer_id(business_id=isletme.id, customer_id=current_user.id,
                                         conversation_id=konusma.id)
    return jsonify(ok=True, data={
        "conversation_id": konusma.id, "message_id": cevap_id, "answer": cevap,
        "tools_used": list(araclar), "cards": _kartlar(isletme, konusma),
        "steps": _adimlar(isletme, konusma)})


@bp.post("/api/b/<slug>/confirm")
@limiter.limit(lambda: current_app.config["CHAT_RATE_LIMIT"], key_func=_kullanici_anahtari)
def confirm(slug):
    """Müşterinin onay düğmesi: {"draft_id": 34} -> sohbet cevabıyla aynı biçim."""
    if not current_user.is_authenticated:
        return api_error(401, MESAJLAR[401])
    if not current_user.is_customer:
        return api_error(403, MESAJLAR[403])
    isletme = tenants.get_business_by_slug(slug)
    if isletme is None:
        return api_error(404, MESAJLAR[404])
    govde = request.get_json(silent=True)
    kimlik = govde.get("draft_id") if isinstance(govde, dict) else None
    if type(kimlik) is not int or not 0 < kimlik <= _EN_BUYUK_ID:
        return api_error(400, _GECERSIZ)
    try:
        onay = chat_orders.confirm(business_id=isletme.id, customer_id=current_user.id,
                                   draft_id=kimlik)
    except chat_orders.OnayHatasi as hata:
        return api_error(hata.kod, str(hata))
    return _cevapla(isletme, onay.conversation, onay.answer, [onay.tool])


@bp.post("/api/b/<slug>/feedback")
@limiter.limit(lambda: current_app.config["CHAT_RATE_LIMIT"], key_func=_kullanici_anahtari)
def rate(slug):
    """{"message_id": 12, "rating": 1 | -1} -> {"ok": true, "data": {"message_id", "rating"}}"""
    if not current_user.is_authenticated:
        return api_error(401, MESAJLAR[401])
    if not current_user.is_customer:
        return api_error(403, MESAJLAR[403])
    isletme = tenants.get_business_by_slug(slug)
    if isletme is None:
        return api_error(404, MESAJLAR[404])
    govde = request.get_json(silent=True)
    kimlik = govde.get("message_id") if isinstance(govde, dict) else None
    oy = govde.get("rating") if isinstance(govde, dict) else None
    if (type(kimlik) is not int or not 0 < kimlik <= _EN_BUYUK_ID
            or type(oy) is not int or oy not in feedback.OYLAR):
        return api_error(400, _GECERSIZ)
    kayit = feedback.rate_message(business_id=isletme.id, customer_id=current_user.id,
                                  message_id=kimlik, rating=oy)
    if kayit is None:
        return api_error(404, _CEVAP_YOK)
    return jsonify(ok=True, data={"message_id": kimlik, "rating": kayit.rating})


def _kartlar(isletme, konusma):
    """Kartlar süstür: oluşturulamazsa cevap yine gider, hata log'a yazılır."""
    try:
        return chat_cards.latest_turn_cards(
            business_id=isletme.id, customer_id=current_user.id, conversation_id=konusma.id)
    except Exception:  # noqa: BLE001 - cevap zaten kaydedildi, müşteri onu almalı
        db.session.rollback()
        current_app.logger.exception("Sohbet kartları oluşturulamadı (konuşma %s)", konusma.id)
        return []


def _adimlar(isletme, konusma):
    """Araç adımları hata yutar: oluşturulamazsa cevap yine gider, hata log'a yazılır."""
    try:
        return chat_cards.latest_turn_steps(
            business_id=isletme.id, customer_id=current_user.id, conversation_id=konusma.id)
    except Exception:  # noqa: BLE001 - cevap zaten kaydedildi, müşteri onu almalı
        db.session.rollback()
        current_app.logger.exception("Sohbet araç adımları oluşturulamadı (konuşma %s)", konusma.id)
        return []
