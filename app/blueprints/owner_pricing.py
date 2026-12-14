"""İşletme paneli: fiyat kuralları (SD-10/B).

İşletme fiyat kuralını kodla uğraşmadan kurar. "Kaydetmeden hesapla" düğmesi
formdaki kuralı veritabanına yazmadan, asistanın kullandığı motorla
(services/pricing.calculate) hesaplar. Bozuk kural kaydedilmez.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..forms.owner_pricing import PricingRuleForm
from ..services import pricing, pricing_rules
from ..services.pricing_rules import KuralFormHatasi
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_pricing", __name__, url_prefix="/owner/pricing")
bp.before_request(yalnizca_isletme_sahibi)


def _isletme_id():
    return current_user.business.id


def _deneme(form):
    """Formdaki kuralı kaydetmeden hesaplar: (hesap, hata_metni)."""
    try:
        kural = pricing_rules.taslak(**form.servis_girdisi())
        return pricing.calculate(kural, form.deneme_degerleri()), None
    except (KuralFormHatasi, pricing.FiyatHatasi, ValueError) as hata:
        return None, str(hata)


def _formu_isle(form, kaydet):
    """POST: hesapla ya da kaydet. Kaydedildiyse yönlendirme, değilse (hesap, hata)."""
    if not form.validate_on_submit():
        return None, None, None
    if form.hesapla.data:
        hesap, hata = _deneme(form)
        return None, hesap, hata
    try:
        kaydet(**form.servis_girdisi())
    except KuralFormHatasi as hata:
        return None, None, str(hata)
    return redirect(url_for(".index")), None, None


@bp.get("")
def index():
    return render_template("owner/pricing.html",
                           rules=pricing_rules.list_rules(business_id=_isletme_id()))


@bp.route("/new", methods=["GET", "POST"])
def new():
    form = PricingRuleForm()

    def kaydet(**girdi):
        pricing_rules.create_rule(business_id=_isletme_id(), **girdi)
        flash("Fiyat kuralı eklendi. Asistan fiyat sorularında bunu kullanır.", "success")

    yonlendir, hesap, hata = _formu_isle(form, kaydet)
    if yonlendir:
        return yonlendir
    return render_template("owner/pricing_form.html", form=form, baslik="Yeni fiyat kuralı",
                           hesap=hesap, hata=hata)


@bp.route(f"/<{KIMLIK}:rule_id>/edit", methods=["GET", "POST"])
def edit(rule_id):
    kural = pricing_rules.get_rule(business_id=_isletme_id(), rule_id=rule_id)
    if kural is None:
        abort(404)
    form = PricingRuleForm()

    def kaydet(**girdi):
        pricing_rules.update_rule(business_id=_isletme_id(), rule_id=kural.id, **girdi)
        flash("Fiyat kuralı güncellendi.", "success")

    if request.method == "GET":
        form.kuraldan_doldur(kural)
    yonlendir, hesap, hata = _formu_isle(form, kaydet)
    if yonlendir:
        return yonlendir
    return render_template("owner/pricing_form.html", form=form, baslik="Fiyat kuralını düzenle",
                           hesap=hesap, hata=hata)


@bp.post(f"/<{KIMLIK}:rule_id>/active")
def set_active(rule_id):
    aktif = request.form.get("active") == "1"
    if pricing_rules.set_rule_active(business_id=_isletme_id(), rule_id=rule_id,
                                     active=aktif) is None:
        abort(404)
    flash("Kural kullanıma açıldı." if aktif else "Kural pasife alındı.", "success")
    return redirect(url_for(".index"))
