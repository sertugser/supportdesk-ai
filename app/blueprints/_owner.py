"""İşletme paneli görünümlerinin ortak erişim denetimi.

Rol denetimi SD-02/B'deki app/roles.py'dendir. Panel görünümleri işletme
kimliğini yalnızca current_user.business'tan alır; URL'deki kimlikler servis
katmanında bu işletmeyle filtrelenir, başka işletmenin kaydı 404 olur.
"""
from flask import abort, redirect, request, url_for
from flask_login import current_user

from ..models import ROLE_OWNER
from ..roles import rol_denetimi

# URL'deki kimlikler için dönüştürücü: aşırı büyük sayı 404 olur, hata değil.
KIMLIK = "int(min=1, max=2147483647)"


def yalnizca_isletme_sahibi():
    """before_request: girişsiz -> giriş sayfası; sahip olmayan -> 403;
    işletmesi olmayan sahip -> işletme oluşturma (SD-02/D)."""
    cevap = rol_denetimi(ROLE_OWNER)
    if cevap is not None:
        return cevap
    if current_user.business is None:
        if request.method == "GET":
            return redirect(url_for("owner_business.create"))
        abort(403)
    return None
