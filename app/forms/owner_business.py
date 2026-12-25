"""İşletme oluşturma ve temel ayarlar formu (SD-02/D)."""
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, ValidationError

from ..services.tenants import normalize_slug, slug_hatasi


def _kirp(deger):
    return deger.strip() if isinstance(deger, str) else deger


def _slug_dogrula(form, field):
    hata = slug_hatasi(field.data) if field.data else None  # boşsa addan üretilir
    if hata:
        raise ValidationError(hata)


class BusinessForm(FlaskForm):
    name = StringField("İşletme adı", filters=[_kirp], validators=[
        DataRequired("İşletme adı gerekli."), Length(max=100)])
    description = TextAreaField("Kısa açıklama", filters=[_kirp], validators=[Length(max=1000)])
    slug = StringField("Sayfa adresi (/b/...)", filters=[normalize_slug], validators=[_slug_dogrula])
    submit = SubmitField("Kaydet")
