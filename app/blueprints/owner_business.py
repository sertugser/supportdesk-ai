"""İşletme paneli: işletme oluşturma ve temel ayarlar (SD-02/D).

Bir işletme sahibi = bir işletme. İşletmesi olmayan sahip panelin her
sayfasından buradaki oluşturma akışına yönlenir (_owner.py).
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..forms.owner_business import BusinessForm
from ..models import ROLE_OWNER
from ..roles import role_required
from ..services import tenants

bp = Blueprint("owner_business", __name__, url_prefix="/owner")


def _kaydet(form, islem):
    try:
        return islem()
    except tenants.IsletmeHatasi as hata:
        hedef = getattr(form, hata.alan, None) if hata.alan else None
        if hedef is not None:
            hedef.errors = [str(hata)]
        else:
            flash(str(hata), "danger")
        return None


@bp.route("/business/new", methods=["GET", "POST"])
@role_required(ROLE_OWNER)
def create():
    if current_user.business is not None:
        return redirect(url_for(".settings"))
    form = BusinessForm()
    if form.validate_on_submit():
        isletme = _kaydet(form, lambda: tenants.create_business(
            current_user, form.name.data, form.slug.data, form.description.data))
        if isletme is not None:
            flash(f"İşletmeniz oluşturuldu. Sohbet adresiniz: /b/{isletme.slug}", "success")
            return redirect(url_for(".settings"))
    return render_template("owner/business_form.html", form=form, baslik="İşletmeni oluştur",
                           isletme=None)


@bp.route("/settings", methods=["GET", "POST"])
@role_required(ROLE_OWNER)
def settings():
    isletme = current_user.business
    if isletme is None:
        return redirect(url_for(".create"))
    form = BusinessForm()
    if form.validate_on_submit():
        if _kaydet(form, lambda: tenants.update_business(
                isletme, form.name.data, form.slug.data, form.description.data)):
            flash("İşletme bilgileri güncellendi.", "success")
            return redirect(url_for(".settings"))
    if request.method == "GET":
        form.name.data, form.slug.data = isletme.name, isletme.slug
        form.description.data = isletme.description
    return render_template("owner/business_form.html", form=form, baslik="İşletme ayarları",
                           isletme=isletme)
