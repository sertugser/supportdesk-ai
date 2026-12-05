"""Genel sayfalar ve sağlık kontrolü."""
from flask import Blueprint, jsonify, render_template
from flask_login import login_required

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    # Geçici: gerçek ana sayfa SD-03/D'de gelecek.
    return "SupportDesk AI çalışıyor."


@bp.get("/health")
def health():
    return jsonify(status="ok")


@bp.get("/me")
@login_required
def me():
    # Geçici hesap sayfası: rol bazlı yönlendirme SD-02/B'de.
    return render_template("me.html")
