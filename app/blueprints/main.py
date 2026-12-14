"""Genel sayfalar ve sağlık kontrolü."""
from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    # Tanıtım ve iki örnek site. Müşteriler için işletme listesi yoktur (SD-03/D).
    return render_template("index.html")


@bp.get("/health")
def health():
    return jsonify(status="ok")


@bp.get("/me")
@login_required
def me():
    # İşletmesi olmayan sahip önce işletmesini oluşturur (SD-02/D).
    if current_user.is_owner and current_user.business is None:
        return redirect(url_for("owner_business.create"))
    return render_template("me.html")
