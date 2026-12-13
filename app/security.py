"""Oturum ve sayfa güvenliği (SD-02/C).

- Clickjacking: her yanıt iframe içinde açılmayı yasaklar. Tek istisna,
  işletmenin kendi sitesine gömdüğü sohbet sayfası /b/<slug>/embed.
- CSRF: CSRFProtect (app/extensions.py) tüm POST isteklerinde belirteç ister.
  Formlar gizli alanla, fetch istekleri base.html'deki
  <meta name="csrf-token"> değerini X-CSRFToken başlığıyla gönderir.
"""
import re

# /b/<slug>/embed ve altı; slug kuralı docs/db-schema.md'deki gibi.
_GOMULEBILIR = re.compile(r"^/b/[a-z0-9-]+/embed/?$")


def gomulebilir_mi(yol):
    return bool(_GOMULEBILIR.match(yol))


def register_security_headers(app):
    @app.after_request
    def _guvenlik_basliklari(cevap):
        from flask import request

        cevap.headers.setdefault("X-Content-Type-Options", "nosniff")
        cevap.headers.setdefault("Referrer-Policy", "same-origin")
        if gomulebilir_mi(request.path):
            # Sohbet kutusu her siteye gömülebilir; X-Frame-Options buna izin
            # veren bir değer taşımadığı için yalnızca CSP kullanılır.
            cevap.headers["Content-Security-Policy"] = "frame-ancestors *"
        else:
            cevap.headers["X-Frame-Options"] = "DENY"
            cevap.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        return cevap
