"""Rol tabanlı erişim kontrolü (SD-02/B).

Kurallar:
- Giriş yapmamış kullanıcı korumalı sayfada giriş sayfasına yönlenir.
- Rolü uymayan kullanıcı 403 alır (müşteri işletme panelini göremez).
- İşletme sahibi yalnızca kendi işletmesini yönetir: panel görünümleri
  business_id'yi URL'den değil, her zaman current_user.business'tan alır.
  Başka işletmenin kaydı servis katmanında bulunamaz, görünüm 404 döner.
"""
from functools import wraps

from flask import abort
from flask_login import current_user

from .extensions import login_manager
from .models import ROLES


def rol_denetimi(rol):
    """Erişim yoksa döndürülecek cevap; erişim varsa None.

    Blueprint'lerde before_request olarak da kullanılabilsin diye ayrı tutulur.
    """
    if rol not in ROLES:
        raise ValueError(f"Bilinmeyen rol: {rol}")
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if current_user.role != rol:
        abort(403)
    return None


def role_required(rol):
    """Görünüm dekoratörü: @role_required('owner') ya da @role_required('customer')."""
    if rol not in ROLES:
        raise ValueError(f"Bilinmeyen rol: {rol}")

    def dekorator(gorunum):
        @wraps(gorunum)
        def sarili(*args, **kwargs):
            cevap = rol_denetimi(rol)
            if cevap is not None:
                return cevap
            return gorunum(*args, **kwargs)

        return sarili

    return dekorator
