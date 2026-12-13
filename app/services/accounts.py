"""Hesap işlemleri: kayıt kuralı, kullanıcı oluşturma, giriş doğrulama."""
from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import ROLE_CUSTOMER, User

# Kullanıcı bulunamadığında da şifre kontrolü yapılır; böylece yanıt süresinden
# kullanıcı adının var olup olmadığı anlaşılmaz.
_SAHTE_HASH = generate_password_hash("zamanlama-esitleme")


def normalize_username(username):
    return (username or "").strip().lower()


def kayit_izinli_mi(email):
    """Kayıt kuralının tek yeri.

    IZIN_VERILEN_ALAN_ADI boşsa herkes kayıt olabilir. Doluysa yalnızca o alan
    adındaki e-posta adresleri (ör. ad@ogrenci.edu.tr) kabul edilir.
    """
    alan_adi = (current_app.config.get("IZIN_VERILEN_ALAN_ADI") or "").strip().lower()
    if not alan_adi:
        return True
    email = (email or "").strip().lower()
    return email.endswith("@" + alan_adi)


def username_taken(username):
    return db.session.query(User.id).filter_by(username=normalize_username(username)).first() is not None


def create_user(username, password, role, email=None):
    user = User(
        username=normalize_username(username),
        email=(email or "").strip().lower() or None,
        role=role,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def authenticate(username, password):
    """Kullanıcı adı ve şifre doğruysa kullanıcıyı, değilse None döndürür."""
    user = db.session.query(User).filter_by(username=normalize_username(username)).first()
    if user is None:
        check_password_hash(_SAHTE_HASH, password or "")
        return None
    return user if user.check_password(password or "") else None


def get_customer_by_username(username):
    """Müşteri rolündeki kullanıcı; yoksa ya da rol farklıysa None."""
    return (
        db.session.query(User)
        .filter_by(username=normalize_username(username), role=ROLE_CUSTOMER)
        .one_or_none()
    )
