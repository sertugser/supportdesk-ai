"""Genel sayfalar ve sağlık kontrolü."""
from flask import Blueprint, jsonify

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    # Geçici: gerçek ana sayfa SD-03/D'de gelecek.
    return "SupportDesk AI çalışıyor."


@bp.get("/health")
def health():
    return jsonify(status="ok")
