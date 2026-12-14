"""İşletme paneli: destek kayıtları (SD-10/C).

Ajanın create_ticket aracıyla açtığı kayıtlar burada listelenir. Sahip durumu
değiştirir (açık, işlemde, kapalı) ve not ekler. Kayıt detayında, kaydın
açıldığı konuşmanın müşteriye görünen mesajları da gösterilir. Menüdeki rozet
açık (henüz ele alınmamış) kayıt sayısıdır.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..models import TICKET_PRIORITIES, TICKET_STATUSES
from ..services import customer_account, tickets
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_tickets", __name__, url_prefix="/owner/tickets")
bp.before_request(yalnizca_isletme_sahibi)


def _isletme_id():
    return current_user.business.id


@bp.app_context_processor
def acik_kayit_sayisi():
    """Menü rozeti: yalnızca işletmesi olan sahip için hesaplanır."""
    def sayi():
        if (current_user.is_authenticated and current_user.is_owner
                and current_user.business is not None):
            return tickets.count_open_tickets(business_id=current_user.business.id)
        return 0

    return {"acik_kayit_sayisi": sayi}


@bp.get("")
def index():
    durum = request.args.get("status")
    if durum not in TICKET_STATUSES:
        durum = None
    return render_template("owner/tickets.html", secili=durum, statuses=TICKET_STATUSES,
                           priorities=TICKET_PRIORITIES,
                           tickets=tickets.list_tickets(business_id=_isletme_id(), status=durum))


@bp.get(f"/<{KIMLIK}:ticket_id>")
def detail(ticket_id):
    kayit = tickets.get_ticket(business_id=_isletme_id(), ticket_id=ticket_id)
    if kayit is None:
        abort(404)
    mesajlar = customer_account.visible_messages(kayit.conversation) if kayit.conversation else []
    return render_template("owner/ticket_detail.html", ticket=kayit, mesajlar=mesajlar,
                           statuses=TICKET_STATUSES, priorities=TICKET_PRIORITIES,
                           not_siniri=tickets.NOT_UZUNLUK)


@bp.post(f"/<{KIMLIK}:ticket_id>")
def update(ticket_id):
    durum = request.form.get("status", "")
    not_ = request.form.get("owner_note", "")
    if durum not in TICKET_STATUSES or len(not_) > tickets.NOT_UZUNLUK:
        flash("Durum ya da not geçersiz.", "danger")
        return redirect(url_for(".detail", ticket_id=ticket_id))
    if tickets.update_ticket(business_id=_isletme_id(), ticket_id=ticket_id, status=durum,
                             owner_note=not_) is None:
        abort(404)
    flash("Kayıt güncellendi.", "success")
    return redirect(url_for(".detail", ticket_id=ticket_id))
