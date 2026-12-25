"""Ana sayfa örnek sohbeti: yazma efekti JS ile gelir, metin HTML'de kalır."""


def test_ornek_sohbet_metni_html_de_ve_betik_yuklu(client):
    sayfa = client.get("/").get_data(as_text=True)
    # JS çalışmazsa sohbet tam görünür kalsın: mesajlar sunucu HTML'inde.
    assert "data-ornek-sohbet" in sayfa
    assert "200 gram, 3 saatlik PLA baskı kaça olur?" in sayfa
    assert "Siparişiniz kargoya verildi, 1-3 iş günü içinde elinizde olur." in sayfa
    assert "/static/js/ornek-sohbet.js" in sayfa
    # "Tekrar oynat" düğmesi JS yoksa gizli kalır.
    assert 'class="btn btn-link btn-sm p-0 ornek-tekrar d-none" data-ornek-tekrar' in sayfa


def test_ornek_sohbet_betigi_sunuluyor(client):
    cevap = client.get("/static/js/ornek-sohbet.js")
    assert cevap.status_code == 200
    assert "prefers-reduced-motion" in cevap.get_data(as_text=True)
