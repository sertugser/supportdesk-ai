"""İşletme paneli: konuşma geçmişi, asistanın adımları (SD-11/B), 👎 alan cevaplar
(SD-11/C) ve cevaplanamayan sorular raporu (SD-11/D)."""
from flask import Blueprint, abort, render_template
from flask_login import current_user

from ..services import agent_log, feedback, reports
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_conversations", __name__, url_prefix="/owner/conversations")
bp.before_request(yalnizca_isletme_sahibi)


@bp.get("")
def index():
    isletme_id = current_user.business.id
    return render_template("owner/conversations.html", satirlar=agent_log.list_conversations(
        business_id=isletme_id), sinir=agent_log.LISTE_SINIRI,
        oylar=feedback.counts(business_id=isletme_id))


@bp.get("/feedback")
def negative():
    isletme_id = current_user.business.id
    return render_template("owner/feedback.html", satirlar=feedback.list_negative(
        business_id=isletme_id), oylar=feedback.counts(business_id=isletme_id),
        sinir=feedback.LISTE_SINIRI)


@bp.get(f"/<{KIMLIK}:conversation_id>")
def detail(conversation_id):
    isletme_id = current_user.business.id
    konusma = agent_log.get_conversation(business_id=isletme_id, conversation_id=conversation_id)
    if konusma is None:
        abort(404)
    turlar = agent_log.conversation_turns(business_id=isletme_id, conversation_id=konusma.id)
    toplam = {"giris": sum(t.giris_token for t in turlar),
              "cikis": sum(t.cikis_token for t in turlar),
              "sure_ms": sum(t.sure_ms for t in turlar)}
    return render_template("owner/conversation_detail.html", konusma=konusma, turlar=turlar,
                           toplam=toplam)


@bp.get("/unanswered")
def unanswered():
    isletme_id = current_user.business.id
    satirlar = reports.unanswered(business_id=isletme_id)
    return render_template("owner/unanswered.html", gruplar=reports.group_questions(satirlar),
                           toplam=len(satirlar), nedenler=reports.NEDENLER, gun=reports.RAPOR_GUN,
                           oylar=feedback.counts(business_id=isletme_id))
