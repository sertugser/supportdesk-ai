"""İşletme paneli bilgi/SSS formu (SD-10/A)."""
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length

from ..services.knowledge import BASLIK_UZUNLUK, ICERIK_UZUNLUK


def _kirp(deger):
    return deger.strip() if isinstance(deger, str) else deger


class KnowledgeForm(FlaskForm):
    title = StringField("Başlık (soru ya da konu)", filters=[_kirp], validators=[
        DataRequired("Başlık gerekli."),
        Length(max=BASLIK_UZUNLUK, message=f"Başlık en fazla {BASLIK_UZUNLUK} karakter olabilir.")])
    content = TextAreaField("İçerik (cevap)", filters=[_kirp], validators=[
        DataRequired("İçerik boş olamaz."),
        Length(max=ICERIK_UZUNLUK, message=f"İçerik en fazla {ICERIK_UZUNLUK} karakter olabilir.")])
    submit = SubmitField("Kaydet")
