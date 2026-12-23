"""İşletme paneli: destek kayıtları (SD-10/C).

Ajanın create_ticket aracıyla açtığı kayıtlar burada listelenir. Sahip durumu
değiştirir (açık, işlemde, kapalı) ve not ekler. Kayıt detayında, kaydın
açıldığı konuşmanın müşteriye görünen mesajları da gösterilir. Menüdeki rozet
açık (henüz ele alınmamış) kayıt sayısıdır.

Sahip müşteriye yanıt yazar; isterse yapay zekâdan taslak alır (agent/draft.py).
Taslak yalnızca yanıt kutusuna gelir, sahip "Yanıtı gönder" demeden müşteriye gitmez.
"""
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..agent import draft as taslak
from ..agent import llm
from ..extensions import db, limiter
from ..models import TICKET_PRIORITIES, TICKET_STATUSES
from ..services import customer_account, tickets, usage
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_tickets", __name__, url_prefix="/owner/tickets")
bp.before_request(yalnizca_isletme_sahibi)

_KOTA = "İşletmenizin günlük yapay zekâ kotası doldu. Yanıtı kendiniz yazabilirsiniz."
_TASLAK_YOK = "Taslak hazırlanamadı. Biraz sonra yeniden deneyin ya da yanıtı kendiniz yazın."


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


def _kayit(ticket_id):
    kayit = tickets.get_ticket(business_id=_isletme_id(), ticket_id=ticket_id)
    if kayit is None:
        abort(404)
    return kayit


def _sayfa(kayit, yanit="", karar=""):
    mesajlar = customer_account.visible_messages(kayit.conversation) if kayit.conversation else []
    return render_template("owner/ticket_detail.html", ticket=kayit, mesajlar=mesajlar,
                           statuses=TICKET_STATUSES, priorities=TICKET_PRIORITIES,
                           not_siniri=tickets.NOT_UZUNLUK, yanit=yanit, karar=karar,
                           yanit_siniri=tickets.YANIT_UZUNLUK, karar_siniri=taslak.KARAR_UZUNLUK)


@bp.get(f"/<{KIMLIK}:ticket_id>")
def detail(ticket_id):
    return _sayfa(_kayit(ticket_id))


@bp.post(f"/<{KIMLIK}:ticket_id>/draft")
@limiter.limit(lambda: current_app.config["CHAT_RATE_LIMIT"],
               key_func=lambda: f"user:{current_user.get_id()}")
def draft(ticket_id):
    """Yanıt kutusunu taslakla doldurup sayfayı yeniden gösterir; hiçbir şey göndermez."""
    kayit = _kayit(ticket_id)
    karar = request.form.get("decision", "").strip()
    if len(karar) > taslak.KARAR_UZUNLUK:
        flash(f"Kararınız en fazla {taslak.KARAR_UZUNLUK} karakter olabilir.", "danger")
        return _sayfa(kayit, karar=karar)
    ayar = current_app.config
    if usage.token_usage_today(business_id=kayit.business_id, limit=ayar["GUNLUK_TOKEN_LIMITI"],
                               warn_ratio=ayar["TOKEN_UYARI_ORANI"])["exceeded"]:
        flash(_KOTA, "warning")
        return _sayfa(kayit, karar=karar)
    try:
        metin = taslak.draft_reply(current_user.business, kayit, karar)
    except llm.LLMError as hata:
        db.session.rollback()
        current_app.logger.error("Hata kategorisi llm: %s: %s", type(hata).__name__, hata)
        flash(_TASLAK_YOK, "danger")
        return _sayfa(kayit, karar=karar)
    return _sayfa(kayit, yanit=metin[:tickets.YANIT_UZUNLUK], karar=karar)


@bp.post(f"/<{KIMLIK}:ticket_id>/reply")
def reply(ticket_id):
    kayit = _kayit(ticket_id)
    metin = request.form.get("content", "").replace("\r\n", "\n")
    try:
        tickets.add_reply(business_id=kayit.business_id, ticket_id=kayit.id, content=metin)
    except ValueError:
        flash(f"Yanıt boş olamaz ve en fazla {tickets.YANIT_UZUNLUK} karakter olabilir.", "danger")
        return _sayfa(kayit, yanit=metin)
    flash("Yanıt gönderildi. Müşteri bunu Destek kayıtlarım sayfasında görür.", "success")
    return redirect(url_for(".detail", ticket_id=kayit.id))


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
