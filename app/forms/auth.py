from flask_wtf import FlaskForm
from wtforms import PasswordField, RadioField, SelectChoice, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional, Regexp

from ..models import ROLE_CUSTOMER, ROLE_OWNER


class RegisterForm(FlaskForm):
    username = StringField(
        "Kullanıcı adı",
        validators=[
            DataRequired("Kullanıcı adı gerekli."),
            Regexp(
                r"^[A-Za-z0-9._-]{3,40}$",
                message="3-40 karakter; yalnızca harf (Türkçe karakter hariç), rakam, nokta, alt çizgi ve tire.",
            ),
        ],
    )
    email = StringField(
        "E-posta (isteğe bağlı)",
        validators=[
            Optional(),
            Length(max=254),
            Regexp(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", message="Geçerli bir e-posta adresi girin."),
        ],
    )
    password = PasswordField(
        "Şifre",
        validators=[DataRequired("Şifre gerekli."), Length(min=8, max=128, message="Şifre en az 8 karakter olmalı.")],
    )
    password_confirm = PasswordField(
        "Şifre (tekrar)",
        validators=[DataRequired("Şifreyi tekrar girin."), EqualTo("password", message="Şifreler eşleşmiyor.")],
    )
    role = RadioField(
        "Hesap türü",
        choices=[SelectChoice(ROLE_CUSTOMER, "Müşteri"), SelectChoice(ROLE_OWNER, "İşletme sahibi")],
        default=ROLE_CUSTOMER,
        validators=[DataRequired("Hesap türü seçin.")],
    )
    submit = SubmitField("Kayıt ol")


class LoginForm(FlaskForm):
    username = StringField("Kullanıcı adı", validators=[DataRequired("Kullanıcı adı gerekli."), Length(max=40)])
    password = PasswordField("Şifre", validators=[DataRequired("Şifre gerekli."), Length(max=128)])
    submit = SubmitField("Giriş yap")

