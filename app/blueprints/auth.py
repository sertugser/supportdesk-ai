"""Kayıt, giriş ve çıkış."""
from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from ..extensions import db, limiter, login_manager
from ..forms.auth import LoginForm, RegisterForm
from ..models import User
from ..services.accounts import authenticate, create_user, kayit_izinli_mi, username_taken

bp = Blueprint("auth", __name__)

GIRIS_HATASI = "Kullanıcı adı veya şifre hatalı."


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def guvenli_next(hedef):
    """Yalnızca bu sitenin içindeki göreli yolları kabul eder (açık yönlendirme engeli)."""
    if not hedef:
        return None
    hedef = hedef.strip()
    if not hedef.startswith("/") or hedef.startswith("//") or "\\" in hedef:
        return None
    if any(ord(karakter) < 32 for karakter in hedef):
        return None
    parcalar = urlsplit(hedef)
    if parcalar.scheme or parcalar.netloc:
        return None
    return hedef


def _giris_sonrasi_adres():
    return guvenli_next(request.args.get("next")) or url_for("main.me")


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit(lambda: current_app.config["REGISTER_RATE_LIMIT"], methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.me"))

    form = RegisterForm()
    if form.validate_on_submit():
        if username_taken(form.username.data):
            form.username.errors = ["Bu kullanıcı adı alınmış."]
        elif not kayit_izinli_mi(form.email.data):
            alan_adi = current_app.config["IZIN_VERILEN_ALAN_ADI"]
            form.email.errors = [f"Kayıt yalnızca @{alan_adi} uzantılı e-posta adresleriyle yapılabilir."]
        else:
            try:
                user = create_user(
                    form.username.data, form.password.data, form.role.data, email=form.email.data
                )
            except IntegrityError:
                # Aynı anda gelen iki kayıt isteği: veritabanındaki benzersizlik kuralı yakalar.
                db.session.rollback()
                form.username.errors = ["Bu kullanıcı adı alınmış."]
            else:
                login_user(user)
                flash("Kaydınız tamamlandı, hoş geldiniz.", "success")
                return redirect(url_for("main.me"))

    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit(
    lambda: current_app.config["LOGIN_RATE_LIMIT"],
    methods=["POST"],
    deduct_when=lambda cevap: cevap.status_code != 302,  # başarılı giriş sayılmaz
)
def login():
    if current_user.is_authenticated:
        return redirect(_giris_sonrasi_adres())

    form = LoginForm()
    if form.validate_on_submit():
        user = authenticate(form.username.data, form.password.data)
        if user is not None:
            login_user(user)
            return redirect(_giris_sonrasi_adres())
        flash(GIRIS_HATASI, "danger")

    return render_template("auth/login.html", form=form)


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("Çıkış yaptınız.", "info")
    return redirect(url_for("auth.login"))
