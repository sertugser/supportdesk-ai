"""İşletme paneli: bilgi ve SSS yönetimi (SD-10/A).

Ajan bu kayıtlarda search_knowledge aracıyla arar. "Ajan nasıl buluyor?"
önizlemesi aynı aracı aynı işletmeyle çalıştırır; sonuç ajanın göreceğiyle aynıdır.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..agent.tools import search_knowledge
from ..forms.owner_knowledge import KnowledgeForm
from ..services import knowledge
from ..services.knowledge import BASLIK_UZUNLUK, ICERIK_UZUNLUK
from ._owner import KIMLIK, yalnizca_isletme_sahibi

bp = Blueprint("owner_knowledge", __name__, url_prefix="/owner/knowledge")
bp.before_request(yalnizca_isletme_sahibi)

_SORGU_UZUNLUK = 300


def _isletme_id():
    return current_user.business.id


@bp.get("")
def index():
    sorgu = (request.args.get("q") or "").strip()[:_SORGU_UZUNLUK]
    onizleme = search_knowledge.run({"query": sorgu}, business_id=_isletme_id()) if sorgu else None
    return render_template("owner/knowledge.html",
                           entries=knowledge.list_entries(business_id=_isletme_id()),
                           sorgu=sorgu, onizleme=onizleme)


@bp.route("/new", methods=["GET", "POST"])
def new():
    form = KnowledgeForm()
    if form.validate_on_submit():
        knowledge.create_entry(business_id=_isletme_id(), title=form.title.data,
                               content=form.content.data)
        flash("Bilgi eklendi. Asistan bir sonraki soruda bunu kullanabilir.", "success")
        return redirect(url_for(".index"))
    if request.method == "GET" and request.args.get("title"):
        # Rapordaki "Bilgi ekle" kısayolu (SD-11/D): başlık müşterinin sorusuyla dolar.
        form.title.data = request.args["title"].strip()[:BASLIK_UZUNLUK]
    return render_template("owner/knowledge_form.html", form=form, baslik="Yeni bilgi",
                           sinir=ICERIK_UZUNLUK)


@bp.route(f"/<{KIMLIK}:entry_id>/edit", methods=["GET", "POST"])
def edit(entry_id):
    kayit = knowledge.get_entry(business_id=_isletme_id(), entry_id=entry_id)
    if kayit is None:
        abort(404)
    form = KnowledgeForm()
    if form.validate_on_submit():
        knowledge.update_entry(business_id=_isletme_id(), entry_id=kayit.id,
                               title=form.title.data, content=form.content.data)
        flash("Bilgi güncellendi.", "success")
        return redirect(url_for(".index"))
    if request.method == "GET":
        form.title.data, form.content.data = kayit.title, kayit.content
    return render_template("owner/knowledge_form.html", form=form, baslik="Bilgiyi düzenle",
                           sinir=ICERIK_UZUNLUK)


@bp.post(f"/<{KIMLIK}:entry_id>/delete")
def delete(entry_id):
    if not knowledge.delete_entry(business_id=_isletme_id(), entry_id=entry_id):
        abort(404)
    flash("Bilgi silindi.", "success")
    return redirect(url_for(".index"))
