"""İşletmeyi herkese açık adresinden (/b/<slug>) bulma (SD-04/B)."""
from ..extensions import db
from ..models import Business


def get_business_by_slug(slug):
    """Slug'ı eşleşen işletme; yoksa None."""
    return db.session.query(Business).filter_by(slug=slug).one_or_none()
