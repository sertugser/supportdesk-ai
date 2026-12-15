"""İşletme paneli: asistan ayarları (SD-11/A).

Ton, çalışma saati, yönlendirme ve "asla yapma" kuralları talimatın veri
bloğuna (agent/prompt.py), açık araçlar araç listesine (tools/registry.py)
girer. İkisi de her mesajda işletmeden okunur: değişiklik sonraki mesajdan
geçerlidir.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..forms.owner_agent import AgentSettingsForm
from ..services import tenants
from ._owner import yalnizca_isletme_sahibi

bp = Blueprint("owner_agent", __name__, url_prefix="/owner/agent")
bp.before_request(yalnizca_isletme_sahibi)


@bp.route("", methods=["GET", "POST"])
def settings():
    isletme = current_user.business
    form = AgentSettingsForm()
    if form.validate_on_submit():
        try:
            tenants.update_agent_settings(
                isletme, tone=form.tone.data, working_hours=form.working_hours.data,
                never_rules=form.never_rules.data, routing_rules=form.routing_rules.data,
                enabled_tools=form.tools.data or [])
        except tenants.IsletmeHatasi as hata:
            flash(str(hata), "danger")
        else:
            flash("Asistan ayarları kaydedildi. Sonraki mesajdan itibaren geçerli.", "success")
            return redirect(url_for(".settings"))
    if request.method == "GET":
        form.tone.data = isletme.tone
        form.working_hours.data = isletme.working_hours
        form.routing_rules.data = isletme.routing_rules
        form.never_rules.data = isletme.never_rules
        form.tools.data = list(isletme.enabled_tools or [])
    return render_template("owner/agent_settings.html", form=form, isletme=isletme)
