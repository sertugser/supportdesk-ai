"""Yerel geliştirme sunucusu: python run.py"""
import os

from app import create_app
from app.extensions import db

app = create_app()


def prepare_database():
    """Eksik tabloları ekler, var olan veriye dokunmaz: güncelleme sonrası eski veritabanı çalışsın."""
    with app.app_context():
        db.create_all()


if __name__ == "__main__":
    prepare_database()
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
