"""İşletme paneli: değerlendirme sonuçları (SD-13/C).

Son çalıştırmanın toplu metrikleri ve önceki çalıştırmaya göre değişim herkese
aynıdır; senaryo tablosunda yalnızca oturumdaki işletmenin senaryoları görünür.
"""
from flask import Blueprint, render_template, request
from flask_login import current_user

from ..services import evaluations
from ._owner import yalnizca_isletme_sahibi

bp = Blueprint("owner_eval", __name__, url_prefix="/owner/eval")
bp.before_request(yalnizca_isletme_sahibi)


@bp.get("")
def index():
    calistirmalar = evaluations.latest_runs(2)
    son = calistirmalar[0] if calistirmalar else None
    onceki = calistirmalar[1] if len(calistirmalar) > 1 else None
    kategori = request.args.get("kategori")
    if kategori not in evaluations.KATEGORILER:
        kategori = None
    yalnizca_hatali = request.args.get("hatali") == "1"
    return render_template(
        "owner/eval.html", son=son, onceki=onceki, kategori=kategori,
        yalnizca_hatali=yalnizca_hatali, kategoriler=evaluations.KATEGORILER,
        skor=evaluations.score_summary(son) if son else None,
        metrikler=evaluations.metric_rows(son, onceki) if son else [],
        kategori_satirlari=evaluations.category_rows(son) if son else [],
        senaryolar=evaluations.scenario_rows(
            son, onceki, business_slug=current_user.business.slug, category=kategori,
            only_failed=yalnizca_hatali) if son else [])
