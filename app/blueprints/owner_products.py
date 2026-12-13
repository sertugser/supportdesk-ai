"""İşletme paneli: ürün ve hizmet yönetimi (SD-09/A)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..forms.owner_products import ProductForm, kurus_cevir
from ..services import products
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_products", __name__, url_prefix="/owner/products")
bp.before_request(yalnizca_isletme_sahibi)


def _isletme_id():
    return current_user.business.id


def _alanlar(form):
    return {
        "name": form.name.data,
        "description": form.description.data or "",
        "unit_price_kurus": kurus_cevir(form.price.data),
        "unit_label": form.unit_label.data,
    }


@bp.get("")
def index():
    urunler = products.list_products(business_id=_isletme_id(), include_inactive=True)
    return render_template("owner/products.html", products=urunler)


@bp.route("/new", methods=["GET", "POST"])
def new():
    form = ProductForm()
    if form.validate_on_submit():
        products.create_product(business_id=_isletme_id(), **_alanlar(form))
        flash("Ürün eklendi.", "success")
        return redirect(url_for(".index"))
    return render_template("owner/product_form.html", form=form, baslik="Yeni ürün")


@bp.route(f"/<{KIMLIK}:product_id>/edit", methods=["GET", "POST"])
def edit(product_id):
    urun = products.get_product(business_id=_isletme_id(), product_id=product_id,
                                include_inactive=True)
    if urun is None:
        abort(404)
    form = ProductForm()
    if form.validate_on_submit():
        products.update_product(business_id=_isletme_id(), product_id=urun.id, **_alanlar(form))
        flash("Ürün güncellendi.", "success")
        return redirect(url_for(".index"))
    if request.method == "GET":
        form.name.data, form.description.data = urun.name, urun.description
        form.unit_label.data = urun.unit_label
        lira, kurus = divmod(urun.unit_price_kurus, 100)
        form.price.data = f"{lira},{kurus:02d}"
    return render_template("owner/product_form.html", form=form, baslik="Ürünü düzenle")


@bp.post(f"/<{KIMLIK}:product_id>/active")
def set_active(product_id):
    aktif = request.form.get("active") == "1"
    urun = products.set_product_active(business_id=_isletme_id(), product_id=product_id,
                                       active=aktif)
    if urun is None:
        abort(404)
    flash("Ürün satışa açıldı." if aktif else "Ürün pasife alındı.", "success")
    return redirect(url_for(".index"))
