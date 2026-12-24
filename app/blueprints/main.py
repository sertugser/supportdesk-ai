"""Genel sayfalar ve sağlık kontrolü."""
from types import SimpleNamespace

from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..models.order import ORDER_STATUSES
from ..services import chat_cards, evaluations

bp = Blueprint("main", __name__)

# Ana sayfadaki örnek sohbetin araç adımı: demo verisindeki PL-2612-0002 (Kargoda, 450,00 TL).
# Gerçek sohbetle aynı yoldan (chat_cards) araç satırına ve sipariş kartına çevrilir;
# böylece örnek, canlı sohbetteki işaretlemeden hiç ayrılmaz.
_ORNEK_ADIM = SimpleNamespace(
    tool_name="get_order_status",
    tool_args={"reference_code": "PL-2612-0002"},
    tool_result={"ok": True, "data": {"reference_code": "PL-2612-0002", "status": "shipped",
                                      "status_label": ORDER_STATUSES["shipped"],
                                      "total": "450,00 TL"}},
    duration_ms=3,
)


def _ornek_tur():
    return {"steps": chat_cards._adim_satirlari([_ORNEK_ADIM]),
            "cards": chat_cards._tur_kartlari([_ORNEK_ADIM])}


@bp.get("/")
def index():
    # İşletme sahibi kendi paneline gider: tanıtım sayfası panel menüsünün yanında açılmasın.
    if current_user.is_authenticated and current_user.is_owner:
        return redirect(url_for("main.me"))
    # Tanıtım ve iki örnek site. Müşteriler için işletme listesi yoktur (SD-03/D).
    return render_template("index.html", olcum=evaluations.home_summary(), ornek=_ornek_tur())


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
