"""Flask komutları: flask init-db, flask drop-db"""
import click
from flask import current_app
from flask.cli import with_appcontext

from .extensions import db


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Eksik tabloları oluşturur (var olan veriye dokunmaz)."""
    from . import models  # noqa: F401  tüm modeller kayıtlı olsun

    db.create_all()
    click.echo(f"Veritabanı hazır: {current_app.config['SQLALCHEMY_DATABASE_URI']}")


@click.command("drop-db")
@click.option("--yes", is_flag=True, help="Onay sormadan sil.")
@with_appcontext
def drop_db_command(yes):
    """Tüm tabloları ve verileri siler."""
    if not yes:
        click.confirm("Tüm tablolar ve veriler silinecek. Emin misiniz?", abort=True)
    from . import models  # noqa: F401

    db.drop_all()
    click.echo("Tüm tablolar silindi.")


def register_cli(app):
    app.cli.add_command(init_db_command)
    app.cli.add_command(drop_db_command)
