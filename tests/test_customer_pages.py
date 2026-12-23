"""Müşteri sayfaları (SD-08/B): Siparişlerim, sohbet geçmişi, kaldığı yerden devam."""
import pytest
from flask import g

from app.extensions import db
from app.models import Business, Conversation, Message
from app.services import orders
from app.services.accounts import create_user

SIFRE = "Parola123!"


@pytest.fixture
def veri(app):
    def temiz_baslat():
        g.pop("_login_user", None)

    app.before_request_funcs.setdefault(None, []).insert(0, temiz_baslat)
    sahip_a, sahip_b = create_user("sahip_a", SIFRE, "owner"), create_user("sahip_b", SIFRE, "owner")
    ayse, mehmet = create_user("ayse", SIFRE, "customer"), create_user("mehmet", SIFRE, "customer")
    a = Business(owner=sahip_a, name="PrintLab 3D", slug="printlab-3d")
    b = Business(owner=sahip_b, name="Kağıt Köşesi", slug="kagit-kosesi")
    db.session.add_all([a, b])
    db.session.commit()

    def siparis(isletme, musteri, ad):
        return orders.create_order(business_id=isletme.id, customer_id=musteri.id,
                                   items=[{"description": ad, "quantity": 1, "unit_price_kurus": 1000}]).id

    def konusma(isletme, musteri, *satirlar):
        k = Conversation(business_id=isletme.id, customer_id=musteri.id, title=satirlar[0][1])
        for rol, metin, *arac in satirlar:
            k.messages.append(Message(role=rol, content=metin, tool_name=arac[0] if arac else None,
                                      **(arac[1] if len(arac) > 1 else {})))
        db.session.add(k)
        db.session.commit()
        return k.id

    return {
        "a": a.id, "b": b.id,
        "s_ayse_a": siparis(a, ayse, "Ayşe kupa"),
        "s_ayse_b": siparis(b, ayse, "Ayşe defter"),
        "s_mehmet_a": siparis(a, mehmet, "Mehmet drone"),
        "k_ayse_a": konusma(a, ayse, ("user", "PL-0001 nerede?"),
                            ("assistant", "", "get_order_status"),
                            ("tool", "Sipariş basılıyor", "get_order_status", {
                                "tool_args": {"reference_code": "<img src=x onerror=alert(1)>"},
                                "tool_result": {"ok": True, "message": "", "data": {
                                    "reference_code": "PL-0001", "status": "printing",
                                    "status_label": "Basılıyor", "total": "10,00 TL",
                                    "estimated_delivery": "2026-12-18"}},
                                "duration_ms": 5}),
                            ("assistant", "Siparişiniz basılıyor.")),
        "k_ayse_b": konusma(b, ayse, ("user", "Defter fiyatı?"), ("assistant", "45 TL.")),
        "k_mehmet_a": konusma(a, mehmet, ("user", "Mehmet'in gizli sorusu"),
                              ("assistant", "Mehmet'e özel cevap")),
    }


def _giris(app, ad="ayse"):
    client = app.test_client()
    assert client.post("/login", data={"username": ad, "password": SIFRE}).status_code == 302
    return client


@pytest.mark.parametrize("adres", ["/me/orders", "/me/chats", "/me/orders/1", "/me/chats/1"])
def test_giris_gerekir(app, veri, adres):
    cevap = app.test_client().get(adres)
    assert cevap.status_code == 302 and "/login" in cevap.headers["Location"]


@pytest.mark.parametrize("adres", ["/me/orders", "/me/chats"])
def test_isletme_sahibi_403(app, veri, adres):
    assert _giris(app, "sahip_a").get(adres).status_code == 403


def test_siparislerim_tum_isletmelerdeki_kendi_siparisleri(app, veri):
    html = _giris(app).get("/me/orders").get_data(as_text=True)
    assert f'href="/me/orders/{veri["s_ayse_a"]}"' in html
    assert f'href="/me/orders/{veri["s_ayse_b"]}"' in html
    assert "PrintLab 3D" in html and "Kağıt Köşesi" in html
    assert f'href="/me/orders/{veri["s_mehmet_a"]}"' not in html


def test_siparis_detayi_kalemler_ve_gecmis(app, veri):
    html = _giris(app).get(f"/me/orders/{veri['s_ayse_a']}").get_data(as_text=True)
    assert "Ayşe kupa" in html and "Hazırlanıyor" in html
    assert 'href="/b/printlab-3d"' in html


def test_baskasinin_siparisi_404(app, veri):
    client = _giris(app)
    assert client.get(f"/me/orders/{veri['s_mehmet_a']}").status_code == 404
    assert client.get("/me/orders/999999").status_code == 404
    assert client.get("/me/orders/99999999999999999999").status_code == 404


def test_sohbetlerim_yalnizca_kendi_konusmalari(app, veri):
    html = _giris(app).get("/me/chats").get_data(as_text=True)
    assert f'href="/me/chats/{veri["k_ayse_a"]}"' in html
    assert f'href="/me/chats/{veri["k_ayse_b"]}"' in html
    assert f'href="/me/chats/{veri["k_mehmet_a"]}"' not in html
    assert "Mehmet" not in html


def test_sohbet_detayi_ham_arac_sonucunu_gostermez(app, veri):
    html = _giris(app).get(f"/me/chats/{veri['k_ayse_a']}").get_data(as_text=True)
    assert "PL-0001 nerede?" in html and "Siparişiniz basılıyor." in html
    assert "Sipariş basılıyor" not in html.replace("Siparişiniz basılıyor", "")  # ham araç sonucu
    assert f'href="/b/printlab-3d?c={veri["k_ayse_a"]}"' in html


def test_baskasinin_sohbeti_404(app, veri):
    client = _giris(app)
    assert client.get(f"/me/chats/{veri['k_mehmet_a']}").status_code == 404
    html = _giris(app, "mehmet").get(f"/me/chats/{veri['k_mehmet_a']}").get_data(as_text=True)
    assert "Mehmet'e özel cevap" in html or "Mehmet&#39;e özel cevap" in html


def test_iki_musteri_birbirinin_verisini_goremez(app, veri):
    mehmet = _giris(app, "mehmet")
    for adres in (f"/me/orders/{veri['s_ayse_a']}", f"/me/orders/{veri['s_ayse_b']}",
                  f"/me/chats/{veri['k_ayse_a']}", f"/me/chats/{veri['k_ayse_b']}",
                  f"/b/printlab-3d?c={veri['k_ayse_a']}"):
        assert mehmet.get(adres).status_code == 404, adres
    liste = mehmet.get("/me/orders").get_data(as_text=True) + mehmet.get("/me/chats").get_data(as_text=True)
    assert "Ayşe" not in liste and "Defter fiyatı" not in liste


def test_kaldigi_yerden_devam_gecmisi_ve_kimligi_verir(app, veri):
    html = _giris(app).get(f"/b/printlab-3d?c={veri['k_ayse_a']}").get_data(as_text=True)
    assert f'data-konusma="{veri["k_ayse_a"]}"' in html
    assert "PL-0001 nerede?" in html and "Siparişiniz basılıyor." in html
    assert "Merhaba! Sipariş durumu" not in html


def test_devam_baska_isletmenin_konusmasiyla_404(app, veri):
    # Ayşe'nin Kağıt Köşesi konuşması PrintLab sayfasında açılmaz.
    assert _giris(app).get(f"/b/printlab-3d?c={veri['k_ayse_b']}").status_code == 404


def test_devamsiz_sayfa_yeni_konusma(app, veri):
    html = _giris(app).get("/b/printlab-3d").get_data(as_text=True)
    assert "data-konusma=" not in html and "Merhaba! Sipariş durumu" in html


def test_mesajlar_kacislanir(app, veri):
    k = db.session.get(Conversation, veri["k_ayse_b"])
    k.messages.append(Message(role="assistant", content="<img src=x onerror=alert(1)>"))
    db.session.commit()
    client = _giris(app)
    for adres in (f"/me/chats/{veri['k_ayse_b']}", f"/b/kagit-kosesi?c={veri['k_ayse_b']}"):
        assert "<img src=x" not in client.get(adres).get_data(as_text=True)


def test_musteri_menusunde_sayfa_baglantilari(app, veri):
    html = _giris(app).get("/me").get_data(as_text=True)
    assert 'href="/me/orders"' in html and 'href="/me/chats"' in html


def test_betik_onceki_konusma_kimligini_okur(client):
    cevap = client.get("/static/js/chat.js")
    kod = cevap.get_data(as_text=True)
    cevap.close()
    assert 'getAttribute("data-konusma")' in kod


def test_sohbet_detayinda_arac_satiri_ve_kart(app, veri):
    html = _giris(app).get(f"/me/chats/{veri['k_ayse_a']}").get_data(as_text=True)
    assert 'class="arac-satiri"' in html and "get_order_status" not in html and "5 ms" not in html
    assert '<span class="arac-baslik">Sipariş sorgulandı</span>' in html and "reference_code=" not in html
    assert 'class="kart kart-siparis"' in html
    assert "<img src=x" not in html  # argüman hiç yazılmaz
    assert html.index("arac-satiri") < html.index("mesaj-asistan") < html.index("kart-siparis")


def test_sohbet_detayinda_siparis_seridi_chat_js_ile_ayni(app, veri):
    html = _giris(app).get(f"/me/chats/{veri['k_ayse_a']}").get_data(as_text=True)
    assert '<li class="tamam">Hazırlanıyor</li>' in html
    assert '<li class="simdi" aria-current="step">Basılıyor</li>' in html
    assert "Tahmini teslim: 18.12.2026" in html and "Tutar: 10,00 TL" in html
    assert "Sipariş kaydından okundu" in html


def test_devam_eden_sohbette_arac_satiri(app, veri):
    html = _giris(app).get(f"/b/printlab-3d?c={veri['k_ayse_a']}").get_data(as_text=True)
    assert 'class="arac-satiri"' in html and 'data-kartlar' in html and 'data-adimlar' in html
    assert html.index("arac-satiri") < html.index("mesaj-asistan") < html.index("kart-siparis")


def test_yeni_sohbette_ve_turu_olmayan_konusmada_arac_alani_yok(app, veri):
    istemci = _giris(app)
    for adres in ("/b/printlab-3d", f"/me/chats/{veri['k_ayse_b']}", "/b/kagit-kosesi/embed"):
        html = istemci.get(adres).get_data(as_text=True)
        assert "data-adimlar" not in html and "data-kartlar" not in html, adres


def test_baska_musterinin_sohbet_adimlari_gorunmez(app, veri):
    mehmet = _giris(app, "mehmet")
    assert mehmet.get(f"/me/chats/{veri['k_ayse_a']}").status_code == 404
    html = mehmet.get(f"/me/chats/{veri['k_mehmet_a']}").get_data(as_text=True)
    assert "Mehmet&#39;e özel cevap" in html or "Mehmet'e özel cevap" in html
    assert "get_order_status" not in html and "onerror" not in html and "PL-0001" not in html


def test_ekler_hatasi_sayfayi_dusurmez(app, veri, monkeypatch):
    from app.services import chat_cards

    def bozuk(**_):
        raise RuntimeError("bozuk")

    monkeypatch.setattr(chat_cards, "conversation_extras", bozuk)
    istemci = _giris(app)
    for adres in (f"/me/chats/{veri['k_ayse_a']}", f"/b/printlab-3d?c={veri['k_ayse_a']}"):
        cevap = istemci.get(adres)
        assert cevap.status_code == 200, adres
        html = cevap.get_data(as_text=True)
        assert "Siparişiniz basılıyor." in html and "data-adimlar" not in html


def _makro(app, ek):
    from flask import render_template_string
    with app.test_request_context():
        return render_template_string(
            '{% from "customer/_tur_ekleri.html" import arac_adimlari, tur_kartlari %}'
            "{{ arac_adimlari(ek) }}|{{ tur_kartlari(ek) }}", ek=ek)


def test_tur_ekleri_hata_satiri_ve_diger_kartlar(app):
    html = _makro(app, {"steps": [
        {"tool": "get_order_status", "args": {}, "summary": "", "ok": False, "ms": None},
        {"tool": "bilinmeyen", "args": {}, "summary": "<img src=x>", "ok": True, "ms": 12}],
        "cards": [
            {"type": "price", "rule": "PLA", "total": "425,00 TL", "steps": ["Temel: 50,00 TL"]},
            {"type": "ticket", "reference_code": "T-1", "created": False},
            {"type": "knowledge", "title": "İade <b>"},
            {"type": "order", "reference_code": "PL-9", "status": "cancelled",
             "status_label": "İptal", "estimated_delivery": None, "total": "", "stages": [],
             "cancelled": True}]})
    assert 'class="arac-satiri arac-hata"' in html and "arac-sure" not in html
    # Bilinmeyen aracın kod adı müşteriye gösterilmez
    assert '<span class="arac-baslik">İşlem yapıldı</span>' in html and "bilinmeyen" not in html
    assert html.count("arac-sonuc") == 1  # boş özet yok
    assert "→ &lt;img src=x&gt;" in html and "<img src=x" not in html
    assert '<div class="kart-toplam"><span>Tahmini toplam</span><strong>425,00 TL</strong></div>' in html
    assert "Destek kaydı T-1 güncellendi" in html
    assert "Kaynak: işletmenin bilgi kaydı “İade &lt;b&gt;”" in html
    assert '<span class="durum-rozet durum-cancelled ms-2">İptal</span>' in html and "kart-serit" not in html
    assert "text-bg-danger" not in html
    assert _makro(app, {}) == "|" and _makro(app, None) == "|"
