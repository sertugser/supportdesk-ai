"""Asistan ayarları formu (SD-11/A)."""
from flask_wtf import FlaskForm
from wtforms import RadioField, SelectChoice, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length
from wtforms.widgets import CheckboxInput, ListWidget

from ..services.tenants import CALISMA_SAATI_UZUNLUK, KURAL_UZUNLUK

TONLAR = [SelectChoice("friendly", "Samimi: sıcak ve yakın, yine de \"siz\" diye hitap eder"),
          SelectChoice("formal", "Resmi: saygılı ve ölçülü")]
ARACLAR = [
    SelectChoice("get_order_status", "Sipariş durumu sorgulama"),
    SelectChoice("search_knowledge", "Bilgi ve SSS'den cevap verme"),
    SelectChoice("estimate_price", "Tahmini fiyat hesaplama"),
    SelectChoice("suggest_products", "Ürün önerme"),
    SelectChoice("prepare_order", "Sipariş alma (müşteri düğmeyle onaylar)"),
    SelectChoice("cancel_order", "Hazırlanan siparişi iptal (müşteri düğmeyle onaylar)"),
    SelectChoice("create_ticket", "Destek kaydı açma"),
]


def _kirp(deger):
    return deger.strip() if isinstance(deger, str) else deger


class AgentSettingsForm(FlaskForm):
    tone = RadioField("Konuşma tonu", choices=TONLAR, validators=[DataRequired("Ton seçin.")])
    working_hours = StringField("Çalışma saatleri", filters=[_kirp],
                                validators=[Length(max=CALISMA_SAATI_UZUNLUK)])
    routing_rules = TextAreaField("Yönlendirme kuralları", filters=[_kirp],
                                  validators=[Length(max=KURAL_UZUNLUK)])
    never_rules = TextAreaField("Asistanın asla yapmayacakları", filters=[_kirp],
                                validators=[Length(max=KURAL_UZUNLUK)])
    tools = SelectMultipleField("Asistanın yapabilecekleri", choices=ARACLAR,
                                widget=ListWidget(prefix_label=False),
                                option_widget=CheckboxInput())
    submit = SubmitField("Kaydet")
