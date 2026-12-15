"""İşletme paneli fiyat kuralı formu (SD-10/B).

Tutarlar TL olarak yazılır ("1,50"), kuruşa çevrilir. Parametre satırlarından
adı boş olanlar yok sayılır. Her satırdaki "deneme" alanı kaydedilmez; yalnızca
"Hesapla" ile kuralı kaydetmeden denemek içindir.
"""
from flask_wtf import FlaskForm
from wtforms import (FieldList, Form, FormField, RadioField, SelectChoice, SelectField,
                     StringField, SubmitField)
from wtforms.validators import DataRequired, Length, Optional

from ..services.pricing_rules import AD_UZUNLUK, EN_COK_PARAMETRE, PARAMETRE_AD_UZUNLUK
from .owner_products import fiyat_dogrula, kurus_cevir

KURAL_TIPLERI = [
    SelectChoice("fixed", "Sabit fiyat"),
    SelectChoice("per_unit", "Birim fiyat x miktar"),
    SelectChoice("linear", "Doğrusal: temel ücret + parametreler"),
]
YUVARLAMA = [SelectChoice("0", "Yuvarlama yok"), SelectChoice("100", "Tam liraya"),
             SelectChoice("500", "5 TL'ye"), SelectChoice("1000", "10 TL'ye")]


def _kirp(deger):
    return deger.strip() if isinstance(deger, str) else deger


def _tl_ya_da_sifir(metin):
    return kurus_cevir(metin) if (metin or "").strip() else 0


class ParametreFormu(Form):
    name = StringField("Parametre", filters=[_kirp], validators=[Optional(), Length(max=PARAMETRE_AD_UZUNLUK)])
    unit = StringField("Birim", filters=[_kirp], validators=[Optional(), Length(max=PARAMETRE_AD_UZUNLUK)])
    coefficient = StringField("Birim fiyat (TL)", filters=[_kirp], validators=[Optional(), fiyat_dogrula])
    deneme = StringField("Deneme değeri", filters=[_kirp], validators=[Optional(), Length(max=30)])


class PricingRuleForm(FlaskForm):
    name = StringField("Kural adı (müşterinin sorduğu ürün ya da hizmet)", filters=[_kirp],
                       validators=[DataRequired("Kural adı gerekli."), Length(max=AD_UZUNLUK)])
    rule_type = RadioField("Kural tipi", choices=KURAL_TIPLERI, default="linear",
                           validators=[DataRequired("Kural tipi seçin.")])
    base = StringField("Temel ücret (TL)", filters=[_kirp], validators=[Optional(), fiyat_dogrula])
    minimum = StringField("Asgari tutar (TL)", filters=[_kirp], validators=[Optional(), fiyat_dogrula])
    rounding = SelectField("Sonucu yukarı yuvarla", choices=YUVARLAMA, default="0")
    parameters = FieldList(FormField(ParametreFormu), min_entries=EN_COK_PARAMETRE,
                           max_entries=EN_COK_PARAMETRE)
    hesapla = SubmitField("Kaydetmeden hesapla")
    submit = SubmitField("Kaydet")

    def servis_girdisi(self):
        """Formdaki değerler, pricing_rules.temizle'nin beklediği biçimde."""
        parametreler = [
            {"name": p.form.name.data, "unit": p.form.unit.data,
             "coefficient_kurus": _tl_ya_da_sifir(p.form.coefficient.data)}
            for p in self.parameters if p.form.name.data
        ]
        return {
            "name": self.name.data, "rule_type": self.rule_type.data,
            "base_kurus": _tl_ya_da_sifir(self.base.data),
            "min_kurus": _tl_ya_da_sifir(self.minimum.data),
            "rounding_kurus": int(self.rounding.data or 0),
            "parameters": parametreler,
        }

    def deneme_degerleri(self):
        """Hesapla için {parametre adı: değer}; boş değerler eksik sayılır."""
        return {p.form.name.data: p.form.deneme.data for p in self.parameters
                if p.form.name.data and p.form.deneme.data}

    def kuraldan_doldur(self, kural):
        def tl(kurus):
            lira, kalan = divmod(kurus or 0, 100)
            return f"{lira},{kalan:02d}"

        self.name.data, self.rule_type.data = kural.name, kural.rule_type
        self.base.data = tl(kural.base_kurus) if kural.base_kurus else ""
        self.minimum.data = tl(kural.min_kurus) if kural.min_kurus else ""
        self.rounding.data = str(kural.rounding_kurus or 0)
        for satir, p in zip(self.parameters, kural.parameters or []):
            satir.form.name.data, satir.form.unit.data = p.get("name"), p.get("unit")
            satir.form.coefficient.data = tl(p.get("coefficient_kurus"))
