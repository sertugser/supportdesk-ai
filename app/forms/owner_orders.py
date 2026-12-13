"""İşletme paneli sipariş formu (SD-09/B)."""
from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    FieldList,
    Form,
    FormField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import DataRequired, Length, Optional

from .owner_products import kurus_cevir

SATIR_SAYISI = 5
_EN_COK_ADET = 100_000


class ItemForm(Form):
    """Bir sipariş kalemi satırı; tamamen boş satır yok sayılır."""

    product_id = SelectField("Ürün", choices=[], validate_choice=False, default="")
    description = StringField("Açıklama", validators=[Length(max=200)])
    quantity = IntegerField("Adet", validators=[Optional()])
    price = StringField("Birim fiyat (TL)")

    def bos_mu(self):
        adet = self.quantity.raw_data[0].strip() if self.quantity.raw_data else ""
        return not (self.product_id.data or (self.description.data or "").strip() or adet
                    or (self.price.data or "").strip())

    def kalem(self):
        """Doğrulanmış satırı servis sözlüğüne çevirir; sorun varsa ValueError."""
        urun = self.product_id.data or ""
        aciklama = (self.description.data or "").strip()
        fiyat = (self.price.data or "").strip()
        if not urun and not aciklama:
            raise ValueError("Ürün seçin ya da açıklama yazın.")
        if urun and not (urun.isdigit() and 0 < int(urun) <= 2147483647):
            raise ValueError("Ürün seçimi geçersiz.")
        adet = self.quantity.data
        if adet is None or not 0 < adet <= _EN_COK_ADET:
            raise ValueError(f"Adet 1 ile {_EN_COK_ADET} arasında olmalı.")
        if not urun and not fiyat:
            raise ValueError("Katalog dışı kalem için birim fiyat yazın.")
        return {
            "product_id": int(urun) if urun else None,
            "description": aciklama,
            "quantity": adet,
            "unit_price_kurus": kurus_cevir(fiyat) if fiyat else None,
        }


class OrderForm(FlaskForm):
    customer = StringField("Müşterinin kullanıcı adı",
                           validators=[DataRequired("Müşteri gerekli."), Length(max=40)])
    estimated_delivery = DateField("Tahmini teslim", validators=[Optional()])
    items = FieldList(FormField(ItemForm), min_entries=SATIR_SAYISI, max_entries=SATIR_SAYISI)
    submit = SubmitField("Siparişi oluştur")

    def kalemler(self):
        """(kalem listesi, hata metinleri)"""
        kalemler, hatalar = [], []
        for sira, satir in enumerate(self.items, 1):
            if satir.form.bos_mu():
                continue
            try:
                kalemler.append(satir.form.kalem())
            except ValueError as hata:
                hatalar.append(f"{sira}. kalem: {hata}")
        if not kalemler and not hatalar:
            hatalar.append("En az bir kalem girin.")
        return kalemler, hatalar
