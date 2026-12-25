"""İşletme paneli: yeni API anahtarı formu."""
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired, Length

from ..services.api_keys import AD_UZUNLUK


class ApiKeyForm(FlaskForm):
    name = StringField("Anahtar adı", filters=[lambda d: d.strip() if isinstance(d, str) else d],
                       validators=[DataRequired("Anahtar adı gerekli."),
                                   Length(max=AD_UZUNLUK, message=f"En fazla {AD_UZUNLUK} karakter.")])
    submit = SubmitField("Anahtar oluştur")
