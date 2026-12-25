"""Müşteri akışı (SD-03/D): işletmenin sohbet sayfası, gömülebilir sohbet ve örnek siteler.

- /b/<slug>: işletmenin sohbet sayfası (giriş gerekir). Müşteriler için işletme
  listesi yoktur; müşteri işletmenin verdiği bağlantıyla ya da sitesindeki
  sohbet düğmesiyle gelir.
- /b/<slug>/embed: başka bir sayfaya <iframe> ile gömülen sade sohbet. Menü ve
  alt bilgi yoktur. /login sayfası iframe içinde açılmadığı (X-Frame-Options:
  DENY) için giriş formu bu sayfanın içindedir ve aynı adrese POST edilir.
- /me/orders, /me/chats, /me/tickets: müşterinin tüm işletmelerdeki kendi
  siparişleri, konuşmaları ve destek kayıtları (SD-08/B). Başkasının kaydı 404'tür.
- /b/<slug>/deneme: içinde yalnızca "Sitene ekle" satırı olan boş sayfa (SD-10/D);
  işletme sahibi kodun nasıl çalıştığını müşteri hesabıyla burada dener.
- /demo/<slug>: iki örnek işletme sitesi. Sağ alttaki sohbet düğmesi
  static/js/widget.js ile gelir; aynı sunucudan sunuldukları için oturum
  çerezi iframe içinde de çalışır.

Gömülü sohbet sitenin rengini alır: widget.js data-color değerini ?renk=RRGGBB
olarak geçirir. Yalnızca altı haneli onaltılık renk kabul edilir; üstündeki yazı
rengi (beyaz ya da koyu) okunurluğa göre seçilir.
"""
import re

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user
from markupsafe import Markup, escape

from ..agent.tools import registry
from ..extensions import db, limiter
from ..forms.auth import LoginForm
from ..models import ORDER_STATUSES, TICKET_STATUSES
from ..roles import role_required
from ..services import chat_cards, chat_suggestions, conversations, customer_account, tenants
from ..services.accounts import authenticate
from ._owner import KIMLIK
from .auth import GIRIS_HATASI

bp = Blueprint("customer", __name__)

# Örnek siteler: slug -> şablon. Demo verisi scripts/seed.py ile kurulur.
ORNEK_SITELER = {
    "printlab-3d": "demo/printlab.html",
    "kagit-kosesi": "demo/kagit_kosesi.html",
}


_RENK = re.compile(r"[0-9A-Fa-f]{6}")
VARSAYILAN_MARKA = "C4532A"  # widget.js'teki varsayılan düğme rengiyle aynı


def _parlaklik(onaltilik):
    """WCAG göreli parlaklık (0 siyah, 1 beyaz)."""
    def kanal(k):
        k = int(k, 16) / 255
        return k / 12.92 if k <= 0.03928 else ((k + 0.055) / 1.055) ** 2.4
    r, g, b = (kanal(onaltilik[i:i + 2]) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def marka_rengi(deger):
    """?renk= değerinden (#RRGGBB ya da RRGGBB) tema; geçersizse varsayılan renk.

    Dönen sözlük: renk (#RRGGBB, büyük harf), yazi (renk zeminindeki yazı rengi),
    ham (adreste taşınacak RRGGBB; geçersizse None).
    """
    ham = (deger or "").strip().lstrip("#")
    if not _RENK.fullmatch(ham):
        ham = None
    renk = (ham or VARSAYILAN_MARKA).upper()
    # Beyaz yazı en az 4.5:1 tutuyorsa beyaz, yoksa koyu yazı.
    beyaz_karsitlik = 1.05 / (_parlaklik(renk) + 0.05)
    yazi = "#FFFFFF" if beyaz_karsitlik >= 4.5 else "#16181D"
    return {"renk": "#" + renk, "yazi": yazi, "ham": ham.upper() if ham else None}


def embed_kodu(slug):
    """İşletmenin sitesine yapıştıracağı tek satır (mutlak adresle, kaçışlanmış)."""
    betik = escape(url_for("static", filename="js/widget.js", _external=True))
    return f'<script src="{betik}" data-business="{escape(slug)}" async></script>'


def _isletme(slug):
    isletme = tenants.get_business_by_slug(slug)
    if isletme is None:
        abort(404)
    return isletme


def _onceki_konusma(isletme):
    """?c=<id> ile kaldığı yerden devam: (konuşma, görünen mesajlar) ya da (None, []).

    Konuşma bu müşterinin ve bu işletmenin değilse 404.
    """
    kimlik = request.args.get("c", type=int)
    if kimlik is None or not current_user.is_customer:
        return None, []
    if not 0 < kimlik < 2**31:
        abort(404)
    konusma = conversations.get_conversation(business_id=isletme.id, customer_id=current_user.id,
                                             conversation_id=kimlik)
    if konusma is None:
        abort(404)
    return konusma, customer_account.visible_messages(konusma)


def _oneriler(isletme, gecmis=()):
    """Yeni sohbette müşteriye öneri soruları; işletme sahibine ya da devam eden sohbette yok."""
    if gecmis or not (current_user.is_authenticated and current_user.is_customer):
        return []
    acik = [arac.name for arac in registry.enabled_tools(isletme)]
    return chat_suggestions.suggestions(business_id=isletme.id, customer_id=current_user.id,
                                        tools=acik)


def _ekler(konusma):
    """Geçmiş turların araç satırları ve kartları; oluşturulamazsa sayfa yine açılır."""
    if konusma is None:
        return {}
    try:
        return chat_cards.conversation_extras(business_id=konusma.business_id,
                                              customer_id=current_user.id,
                                              conversation_id=konusma.id)
    except Exception:  # noqa: BLE001 - ekler yardımcıdır, mesajlar yine görünmeli
        db.session.rollback()
        current_app.logger.exception("Sohbet ekleri oluşturulamadı (konuşma %s)", konusma.id)
        return {}


@bp.get("/b/<slug>")
@login_required
def chat_page(slug):
    isletme = _isletme(slug)
    konusma, gecmis = _onceki_konusma(isletme)
    return render_template("customer/chat.html", isletme=isletme, konusma=konusma, gecmis=gecmis,
                           ekler=_ekler(konusma), oneriler=_oneriler(isletme, gecmis))


@bp.get("/me/orders")
@role_required("customer")
def my_orders():
    return render_template("customer/orders.html",
                           orders=customer_account.list_orders(customer_id=current_user.id))


@bp.get(f"/me/orders/<{KIMLIK}:order_id>")
@role_required("customer")
def my_order(order_id):
    siparis = customer_account.get_order(customer_id=current_user.id, order_id=order_id)
    if siparis is None:
        abort(404)
    return render_template("customer/order_detail.html", order=siparis, statuses=ORDER_STATUSES)


@bp.get("/me/chats")
@role_required("customer")
def my_chats():
    return render_template("customer/chats.html",
                           sohbetler=customer_account.list_conversations(customer_id=current_user.id))


@bp.get(f"/me/chats/<{KIMLIK}:conversation_id>")
@role_required("customer")
def my_chat(conversation_id):
    konusma = customer_account.get_conversation(customer_id=current_user.id,
                                                conversation_id=conversation_id)
    if konusma is None:
        abort(404)
    return render_template("customer/chat_detail.html", konusma=konusma,
                           mesajlar=customer_account.visible_messages(konusma),
                           ekler=_ekler(konusma))


@bp.get("/me/tickets")
@role_required("customer")
def my_tickets():
    return render_template("customer/tickets.html", statuses=TICKET_STATUSES,
                           kayitlar=customer_account.list_tickets(customer_id=current_user.id))


@bp.route("/b/<slug>/embed", methods=["GET", "POST"])
@limiter.limit(
    lambda: current_app.config["LOGIN_RATE_LIMIT"],
    methods=["POST"],
    deduct_when=lambda cevap: cevap.status_code != 302,  # başarılı giriş sayılmaz
)
def embed(slug):
    isletme = _isletme(slug)
    marka = marka_rengi(request.args.get("renk"))
    form = None
    if not current_user.is_authenticated:
        form = LoginForm()
        if form.validate_on_submit():
            user = authenticate(form.username.data, form.password.data)
            if user is not None:
                login_user(user)
                return redirect(url_for("customer.embed", slug=isletme.slug, renk=marka["ham"]))
            flash(GIRIS_HATASI, "danger")
    return render_template("customer/embed.html", isletme=isletme, form=form,
                           oneriler=_oneriler(isletme), marka=marka)


@bp.get("/b/<slug>/deneme")
def try_page(slug):
    isletme = _isletme(slug)
    return render_template("customer/try_page.html", isletme=isletme,
                           kod=Markup(embed_kodu(isletme.slug)))


@bp.get("/demo/<slug>")
def demo_site(slug):
    sablon = ORNEK_SITELER.get(slug)
    if sablon is None:
        abort(404)
    # Demo verisi kurulmamışsa sayfa yine açılır, sohbet kutusu bunu söyler.
    return render_template(sablon, slug=slug, isletme=tenants.get_business_by_slug(slug))
