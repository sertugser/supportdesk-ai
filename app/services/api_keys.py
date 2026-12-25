"""API anahtarları: üretme, listeleme, iptal, doğrulama ve istek kaydı.

Anahtar 256 bit rastgeledir; veritabanında yalnızca SHA-256 özeti durur (şifreler gibi
yavaş özet gerekmez: rastgele değer tahminle bulunamaz). Düz hâli yalnızca create_key
döndürür, bir daha elde edilemez.
"""
import hashlib
import re
import secrets

from sqlalchemy import func

from ..extensions import db
from ..models import ApiKey, ApiRequest
from ..models.base import utcnow
from ._scope import require_id
from .usage import day_start

ONEK = "sda_"
ONEK_UZUNLUK = 12  # panelde gösterilen baş kısım
AD_UZUNLUK = 60
EN_COK_ETKIN = 5
_BICIM = re.compile(r"sda_[A-Za-z0-9_-]{43}")


class AnahtarHatasi(ValueError):
    """Kullanıcıya gösterilebilir doğrulama hatası."""


def _ozet(duz):
    return hashlib.sha256(duz.encode()).hexdigest()


def create_key(*, business_id, name):
    """(kayıt, düz anahtar). Düz anahtar yalnızca burada döner."""
    business_id = require_id(business_id, "business_id")
    name = (name or "").strip()
    if not 0 < len(name) <= AD_UZUNLUK:
        raise AnahtarHatasi(f"Anahtar adı 1-{AD_UZUNLUK} karakter olmalı.")
    etkin = (db.session.query(func.count(ApiKey.id))
             .filter_by(business_id=business_id, revoked_at=None).scalar())
    if etkin >= EN_COK_ETKIN:
        raise AnahtarHatasi(f"En fazla {EN_COK_ETKIN} etkin anahtar olabilir. "
                            "Kullanmadığınız bir anahtarı iptal edin.")
    duz = ONEK + secrets.token_urlsafe(32)
    kayit = ApiKey(business_id=business_id, name=name, prefix=duz[:ONEK_UZUNLUK],
                   key_hash=_ozet(duz))
    db.session.add(kayit)
    db.session.commit()
    return kayit, duz


def list_keys(*, business_id):
    """[{"key", "today", "last_used"}]: etkinler önce, yeniden eskiye."""
    business_id = require_id(business_id, "business_id")
    kayitlar = (db.session.query(ApiKey).filter_by(business_id=business_id)
                .order_by(ApiKey.revoked_at.isnot(None), ApiKey.id.desc()).all())
    son = dict(db.session.query(ApiRequest.api_key_id, func.max(ApiRequest.created_at))
               .filter_by(business_id=business_id).group_by(ApiRequest.api_key_id).all())
    bugun = dict(db.session.query(ApiRequest.api_key_id, func.count(ApiRequest.id))
                 .filter(ApiRequest.business_id == business_id,
                         ApiRequest.created_at >= day_start())
                 .group_by(ApiRequest.api_key_id).all())
    return [{"key": k, "today": bugun.get(k.id, 0), "last_used": son.get(k.id)} for k in kayitlar]


def revoke_key(*, business_id, key_id):
    """Anahtarı kalıcı olarak kapatır; başka işletmeninki None. Kayıt silinmez."""
    business_id, key_id = require_id(business_id, "business_id"), require_id(key_id, "key_id")
    kayit = db.session.query(ApiKey).filter_by(id=key_id, business_id=business_id).one_or_none()
    if kayit is not None and kayit.revoked_at is None:
        kayit.revoked_at = utcnow()
        db.session.commit()
    return kayit


def authenticate(duz):
    """Etkin anahtarın kaydı; yanlış, biçimsiz ya da iptal edilmişse None."""
    if not isinstance(duz, str) or not _BICIM.fullmatch(duz):
        return None
    return db.session.query(ApiKey).filter_by(key_hash=_ozet(duz), revoked_at=None).one_or_none()


def start_request(*, business_id, key_id, daily_limit, now=None):
    """İsteği kaydeder; anahtarın günlük hakkı dolduysa ya da anahtar bu işletmenin değilse None.

    Önce yazılır sonra sayılır: SQLite'ta yazma kilidi istekleri sıraya koyar, aynı anda
    gelen istekler sınırı aşamaz.
    """
    business_id, key_id = require_id(business_id, "business_id"), require_id(key_id, "key_id")
    if db.session.query(ApiKey.id).filter_by(id=key_id, business_id=business_id,
                                             revoked_at=None).first() is None:
        return None
    istek = ApiRequest(business_id=business_id, api_key_id=key_id, created_at=now or utcnow())
    db.session.add(istek)
    db.session.flush()
    bugun = (db.session.query(func.count(ApiRequest.id))
             .filter(ApiRequest.business_id == business_id, ApiRequest.api_key_id == key_id,
                     ApiRequest.created_at >= day_start(now)).scalar())
    if bugun > daily_limit:
        db.session.rollback()
        return None
    db.session.commit()
    return istek


def add_tokens(*, business_id, request_id, input_tokens, output_tokens):
    """Bir model çağrısının token'larını isteğe ekler; başka işletmenin isteğiyse False."""
    business_id = require_id(business_id, "business_id")
    request_id = require_id(request_id, "request_id")
    sayi = (db.session.query(ApiRequest).filter_by(id=request_id, business_id=business_id)
            .update({ApiRequest.input_tokens: ApiRequest.input_tokens + input_tokens,
                     ApiRequest.output_tokens: ApiRequest.output_tokens + output_tokens}))
    db.session.commit()
    return sayi == 1
