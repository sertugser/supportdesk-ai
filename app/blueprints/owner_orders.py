"""İşletme paneli: sipariş yönetimi (SD-09/B)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..forms.owner_orders import OrderForm
from ..models import ORDER_STATUSES
from ..services import accounts, orders, products
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_orders", __name__, url_prefix="/owner/orders")
bp.before_request(yalnizca_isletme_sahibi)


def _isletme_id():
    return current_user.business.id


@bp.get("")
def index():
    durum = request.args.get("status")
    if durum not in ORDER_STATUSES:
        durum = None
    return render_template("owner/orders.html", statuses=ORDER_STATUSES, secili=durum,
                           orders=orders.list_orders(business_id=_isletme_id(), status=durum))


@bp.route("/new", methods=["GET", "POST"])
def new():
    form = OrderForm()
    secenekler = [("", "— katalog dışı —")] + [
        (str(u.id), u.name) for u in products.list_products(business_id=_isletme_id())]
    for satir in form.items:
        satir.form.product_id.choices = secenekler

    hatalar = []
    if form.validate_on_submit():
        kalemler, hatalar = form.kalemler()
        musteri = accounts.get_customer_by_username(form.customer.data)
        if musteri is None:
            hatalar.append("Bu kullanıcı adıyla müşteri bulunamadı.")
        if not hatalar:
            siparis = orders.create_order(
                business_id=_isletme_id(), customer_id=musteri.id, items=kalemler,
                estimated_delivery=form.estimated_delivery.data)
            if siparis is None:
                hatalar.append("Seçilen ürün artık satışta değil.")
            else:
                flash(f"Sipariş oluşturuldu: {siparis.reference_code}", "success")
                return redirect(url_for(".detail", order_id=siparis.id))
    return render_template("owner/order_form.html", form=form, hatalar=hatalar)


@bp.get(f"/<{KIMLIK}:order_id>")
def detail(order_id):
    siparis = orders.get_order(business_id=_isletme_id(), order_id=order_id)
    if siparis is None:
        abort(404)
    return render_template("owner/order_detail.html", order=siparis, statuses=ORDER_STATUSES)


@bp.post(f"/<{KIMLIK}:order_id>/status")
def set_status(order_id):
    durum = request.form.get("status")
    if durum not in ORDER_STATUSES:
        abort(400)
    siparis = orders.update_order_status(
        business_id=_isletme_id(), order_id=order_id, status=durum,
        note=(request.form.get("note") or "").strip()[:200])
    if siparis is None:
        abort(404)
    flash(f"Sipariş durumu: {siparis.status_label}", "success")
    return redirect(url_for(".detail", order_id=siparis.id))
