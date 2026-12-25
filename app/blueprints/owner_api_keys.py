"""İşletme paneli: API anahtarları.

Düz anahtar yalnızca oluşturma cevabında gösterilir. Yönlendirme ve flash kullanılmaz:
flash mesajı oturum çerezine yazılır, çerez imzalıdır ama şifreli değildir.
"""
from flask import (Blueprint, abort, current_app, flash, make_response, redirect,
                   render_template, url_for)
from flask_login import current_user

from ..forms.owner_api_keys import ApiKeyForm
from ..services import api_keys
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_api_keys", __name__, url_prefix="/owner/api-keys")
bp.before_request(yalnizca_isletme_sahibi)


def _sayfa(form, yeni=None):
    return render_template(
        "owner/api_keys.html", form=form, yeni=yeni,
        anahtarlar=api_keys.list_keys(business_id=current_user.business.id),
        gunluk=current_app.config["API_GUNLUK_ISTEK_LIMITI"],
        adres=url_for("public_api.ask", _external=True))


@bp.get("")
def index():
    return _sayfa(ApiKeyForm())


@bp.post("")
def create():
    form = ApiKeyForm()
    if not form.validate_on_submit():
        return _sayfa(form)
    try:
        _, duz = api_keys.create_key(business_id=current_user.business.id, name=form.name.data)
    except api_keys.AnahtarHatasi as hata:
        flash(str(hata), "danger")
        return redirect(url_for(".index"))
    cevap = make_response(_sayfa(ApiKeyForm(formdata=None), yeni=duz))
    cevap.headers["Cache-Control"] = "no-store"
    return cevap


@bp.post(f"/<{KIMLIK}:key_id>/revoke")
def revoke(key_id):
    if api_keys.revoke_key(business_id=current_user.business.id, key_id=key_id) is None:
        abort(404)
    flash("Anahtar iptal edildi. Bu anahtarla gelen istekler artık reddedilir.", "success")
    return redirect(url_for(".index"))
