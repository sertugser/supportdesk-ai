"""İşletme paneli: "Sitene ekle" (SD-10/D).

İşletme sahibi sohbeti kendi sitesine tek satırla ekler. Sayfa yalnızca
oturumdaki işletmenin bağlantısını ve kodunu gösterir (URL'de işletme yok).
Sayfanın sağ altındaki düğme aynı koddur (canlı önizleme). Kodun boş bir
sayfada nasıl çalıştığı /b/<slug>/deneme adresinde denenir.
"""
from flask import Blueprint, render_template, url_for
from flask_login import current_user
from markupsafe import Markup

from ._owner import yalnizca_isletme_sahibi
from .customer import embed_kodu

bp = Blueprint("owner_embed", __name__, url_prefix="/owner/embed")
bp.before_request(yalnizca_isletme_sahibi)


@bp.get("")
def index():
    isletme = current_user.business
    kod = embed_kodu(isletme.slug)
    return render_template(
        "owner/embed.html", isletme=isletme, kod=kod, kod_html=Markup(kod),
        baglanti=url_for("customer.chat_page", slug=isletme.slug, _external=True),
        deneme=url_for("customer.try_page", slug=isletme.slug, _external=True))
