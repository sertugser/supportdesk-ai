"""Müşteri akışı (SD-03/D): işletmenin sohbet sayfası, gömülebilir sohbet ve örnek siteler.

- /b/<slug>: işletmenin sohbet sayfası (giriş gerekir). Müşteriler için işletme
  listesi yoktur; müşteri işletmenin verdiği bağlantıyla ya da sitesindeki
  sohbet düğmesiyle gelir.
- /b/<slug>/embed: başka bir sayfaya <iframe> ile gömülen sade sohbet. Menü ve
  alt bilgi yoktur. /login sayfası iframe içinde açılmadığı (X-Frame-Options:
  DENY) için giriş formu bu sayfanın içindedir ve aynı adrese POST edilir.
- /demo/<slug>: iki örnek işletme sitesi. Sağ alttaki sohbet düğmesi
  static/js/widget.js ile gelir; aynı sunucudan sunuldukları için oturum
  çerezi iframe içinde de çalışır.
"""
from flask import Blueprint, abort, current_app, flash, redirect, render_template, url_for
from flask_login import current_user, login_required, login_user

from ..extensions import limiter
from ..forms.auth import LoginForm
from ..services import tenants
from ..services.accounts import authenticate
from .auth import GIRIS_HATASI

bp = Blueprint("customer", __name__)

# Örnek siteler: slug -> şablon. Demo verisi scripts/seed.py ile kurulur.
ORNEK_SITELER = {
    "printlab-3d": "demo/printlab.html",
    "kagit-kosesi": "demo/kagit_kosesi.html",
}


def _isletme(slug):
    isletme = tenants.get_business_by_slug(slug)
    if isletme is None:
        abort(404)
    return isletme


@bp.get("/b/<slug>")
@login_required
def chat_page(slug):
    return render_template("customer/chat.html", isletme=_isletme(slug))


@bp.route("/b/<slug>/embed", methods=["GET", "POST"])
@limiter.limit(
    lambda: current_app.config["LOGIN_RATE_LIMIT"],
    methods=["POST"],
    deduct_when=lambda cevap: cevap.status_code != 302,  # başarılı giriş sayılmaz
)
def embed(slug):
    isletme = _isletme(slug)
    form = None
    if not current_user.is_authenticated:
        form = LoginForm()
        if form.validate_on_submit():
            user = authenticate(form.username.data, form.password.data)
            if user is not None:
                login_user(user)
                return redirect(url_for("customer.embed", slug=isletme.slug))
            flash(GIRIS_HATASI, "danger")
    return render_template("customer/embed.html", isletme=isletme, form=form)


@bp.get("/demo/<slug>")
def demo_site(slug):
    sablon = ORNEK_SITELER.get(slug)
    if sablon is None:
        abort(404)
    # Demo verisi kurulmamışsa sayfa yine açılır, sohbet kutusu bunu söyler.
    return render_template(sablon, slug=slug, isletme=tenants.get_business_by_slug(slug))
