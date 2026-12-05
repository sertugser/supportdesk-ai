from ..extensions import db
from .base import CreatedAtMixin


class EvalRun(CreatedAtMixin, db.Model):
    """Değerlendirme çalıştırması (SD-14/B). Sistem seviyesi: business_id yok."""

    __tablename__ = "eval_runs"

    id = db.Column(db.Integer, primary_key=True)
    model_name = db.Column(db.String(100), nullable=False)
    prompt_version = db.Column(db.String(30), nullable=False, default="")
    case_count = db.Column(db.Integer, nullable=False, default=0)
    repeats = db.Column(db.Integer, nullable=False, default=1)
    summary = db.Column(db.JSON, nullable=False, default=dict)
    results = db.Column(db.JSON, nullable=False, default=list)
    started_at = db.Column(db.DateTime)
    finished_at = db.Column(db.DateTime)
