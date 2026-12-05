"""Başlangıç testi: uygulama oluşuyor ve /health 200 dönüyor."""


def test_uygulama_olusuyor(app):
    assert app is not None
    assert app.testing


def test_health_200(client):
    yanit = client.get("/health")
    assert yanit.status_code == 200
    assert yanit.get_json() == {"status": "ok"}
