"""İşletme paneli ürün formu (SD-09/A)."""
import re
from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, ValidationError

_EN_BUYUK_TL = 10_000_000
_BINLIK = re.compile(r"\d{1,3}(\.\d{3})+")
_SAYI = re.compile(r"\d+(\.\d{1,2})?")


def kurus_cevir(metin):
    """'1.250,75' -> 125075. Geçersiz, negatif ya da çok büyükse ValueError."""
    metin = (metin or "").strip()
    if metin.startswith("-"):
        raise ValueError("Fiyat negatif olamaz.")
    if "," in metin:
        metin = metin.replace(".", "").replace(",", ".")
    elif _BINLIK.fullmatch(metin):
        metin = metin.replace(".", "")
    if not _SAYI.fullmatch(metin):
        raise ValueError("Geçerli bir fiyat girin (ör. 12,50).")
    tutar = Decimal(metin)
    if tutar > _EN_BUYUK_TL:
        raise ValueError("Fiyat çok büyük.")
    return int(tutar * 100)


def fiyat_dogrula(form, field):
    try:
        kurus_cevir(field.data)
    except ValueError as hata:
        raise ValidationError(str(hata)) from hata


def _kirp(deger):
    return deger.strip() if isinstance(deger, str) else deger


class ProductForm(FlaskForm):
    name = StringField("Ürün adı", filters=[_kirp], validators=[
        DataRequired("Ürün adı gerekli."), Length(max=120)])
    description = TextAreaField("Açıklama", filters=[_kirp], validators=[Length(max=1000)])
    price = StringField("Birim fiyat (TL)", filters=[_kirp], validators=[
        DataRequired("Fiyat gerekli."), fiyat_dogrula])
    unit_label = StringField("Birim (ör. adet, m², 100 adet)", default="adet", filters=[_kirp],
                             validators=[DataRequired("Birim gerekli."), Length(max=30)])
    submit = SubmitField("Kaydet")
