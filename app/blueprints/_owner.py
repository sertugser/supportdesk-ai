"""İşletme paneli görünümlerinin ortak erişim denetimi (SD-09).

SD-02/B'deki rol dekoratörleri gelince bu denetim onlarla değiştirilebilir.
"""
from flask import abort
from flask_login import current_user

from ..extensions import login_manager

# URL'deki kimlikler için dönüştürücü: aşırı büyük sayı 404 olur, hata değil.
KIMLIK = "int(min=1, max=2147483647)"


def yalnizca_isletme_sahibi():
    """before_request: girişsiz -> giriş sayfası; sahip olmayan -> 403."""
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if not current_user.is_owner or current_user.business is None:
        abort(403)
    return None
