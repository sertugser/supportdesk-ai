"""İşletme (tenant) işlemleri: adresten bulma (SD-04/B), oluşturma ve temel ayarlar (SD-02/D)."""
import re

from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import ALL_TOOLS, ROLE_OWNER, TONES, Business

SLUG_UZUNLUK = (3, 50)
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Sitedeki yollarla ya da yanıltıcı adlarla karışmasın.
AYRILMIS_SLUGLAR = frozenset({
    "admin", "api", "app", "auth", "b", "embed", "health", "help", "login", "logout", "me",
    "new", "owner", "register", "root", "settings", "static", "support", "supportdesk",
    "system", "www", "yardim", "yonetici",
})


class IsletmeHatasi(ValueError):
    """Kullanıcıya gösterilebilir doğrulama hatası. alan: hatalı form alanı."""

    def __init__(self, mesaj, alan="slug"):
        super().__init__(mesaj)
        self.alan = alan


def normalize_slug(slug):
    return (slug or "").strip().lower()


_TR_HARF = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def slug_oner(ad):
    """İşletme adından boş bir adres: "Gül Çiçekçilik" -> "gul-cicekcilik", doluysa "-2"."""
    sade = (ad or "").replace("I", "ı").replace("İ", "i").lower().translate(_TR_HARF)
    kok = re.sub(r"[^a-z0-9]+", "-", sade).strip("-")[:SLUG_UZUNLUK[1] - 5].strip("-")
    if slug_hatasi(kok):
        kok = f"isletme-{kok}".strip("-")
    aday, sira = kok, 2
    while _slug_kullaniliyor(aday):
        aday, sira = f"{kok}-{sira}", sira + 1
    return aday


def slug_hatasi(slug):
    """Slug kurala uymuyorsa hata mesajı, uyuyorsa None. Benzersizliğe bakmaz."""
    en_az, en_cok = SLUG_UZUNLUK
    if not en_az <= len(slug) <= en_cok:
        return f"Adres {en_az}-{en_cok} karakter olmalı."
    if not _SLUG.fullmatch(slug):
        return ("Adreste yalnızca küçük harf (a-z), rakam ve tire olabilir; "
                "tire başta, sonda ya da art arda olamaz.")
    if slug in AYRILMIS_SLUGLAR:
        return "Bu adres sistem tarafından ayrılmış, başka bir adres seçin."
    return None


def get_business_by_slug(slug):
    """Slug'ı eşleşen işletme; yoksa None."""
    return db.session.query(Business).filter_by(slug=slug).one_or_none()


def _slug_kullaniliyor(slug, haric_id=None):
    sorgu = db.session.query(Business.id).filter(Business.slug == slug)
    if haric_id is not None:
        sorgu = sorgu.filter(Business.id != haric_id)
    return sorgu.first() is not None


def _dogrula(slug, haric_id=None):
    hata = slug_hatasi(slug)
    if hata:
        raise IsletmeHatasi(hata)
    if _slug_kullaniliyor(slug, haric_id):
        raise IsletmeHatasi("Bu adres başka bir işletme tarafından kullanılıyor.")


def _kaydet():
    try:
        db.session.commit()
    except IntegrityError as hata:  # aynı anda gelen iki istek: benzersizlik kuralı yakalar
        db.session.rollback()
        raise IsletmeHatasi("Bu adres başka bir işletme tarafından kullanılıyor.") from hata


def create_business(owner, name, slug, description=""):
    """İşletme sahibinin tek işletmesini oluşturur. Kural ihlalinde IsletmeHatasi."""
    if owner.role != ROLE_OWNER:
        raise IsletmeHatasi("Yalnızca işletme sahibi işletme oluşturabilir.", alan=None)
    if owner.business is not None:
        raise IsletmeHatasi("Her işletme sahibinin yalnızca bir işletmesi olabilir.", alan=None)
    slug = normalize_slug(slug) or slug_oner(name)
    _dogrula(slug)
    isletme = Business(owner_id=owner.id, name=name.strip(), slug=slug,
                       description=(description or "").strip())
    db.session.add(isletme)
    _kaydet()
    return isletme


def update_business(business, name, slug, description=""):
    """Ad, adres ve açıklamayı günceller. İşletme current_user.business'tan gelmelidir."""
    slug = normalize_slug(slug) or business.slug
    _dogrula(slug, haric_id=business.id)
    business.name = name.strip()
    business.slug = slug
    business.description = (description or "").strip()
    _kaydet()
    return business


# Ajan ayarları (SD-11/A). Uzunluklar formda da sınanır; burada son savunma.
CALISMA_SAATI_UZUNLUK = 200
KURAL_UZUNLUK = 1000


def update_agent_settings(business, *, tone, working_hours, never_rules, routing_rules,
                          enabled_tools):
    """Ton, çalışma saati, kurallar ve açık araçlar. Sonraki mesajdan geçerli olur:
    talimat ve araç listesi her mesajda işletmeden yeniden okunur."""
    if tone not in TONES:
        raise IsletmeHatasi("Geçersiz ton.", alan="tone")
    bilinmeyen = set(enabled_tools) - set(ALL_TOOLS)
    if bilinmeyen:
        raise IsletmeHatasi("Bilinmeyen araç.", alan="tools")
    metinler = {"working_hours": (working_hours, CALISMA_SAATI_UZUNLUK),
                "never_rules": (never_rules, KURAL_UZUNLUK),
                "routing_rules": (routing_rules, KURAL_UZUNLUK)}
    for alan, (metin, siniri) in metinler.items():
        if len((metin or "").strip()) > siniri:
            raise IsletmeHatasi(f"En fazla {siniri} karakter.", alan=alan)
    business.tone = tone
    for alan, (metin, _) in metinler.items():
        setattr(business, alan, (metin or "").strip())
    business.enabled_tools = [ad for ad in ALL_TOOLS if ad in set(enabled_tools)]
    db.session.commit()
    return business
