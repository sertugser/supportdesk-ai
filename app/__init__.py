"""SupportDesk AI: Flask uygulama fabrikası."""
import os
import secrets

from flask import Flask

from .config import Config
from .extensions import csrf, db, limiter, login_manager
from .money import saat, tl


def create_app(config_object=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object or Config)

    os.makedirs(app.instance_path, exist_ok=True)
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        db_path = os.path.join(app.instance_path, "supportdesk.db")
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + db_path

    if not app.config.get("SECRET_KEY"):
        # Geliştirmede .env olmadan da açılsın; her başlatmada oturumlar sıfırlanır.
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        app.logger.warning("SECRET_KEY tanımlı değil, geçici bir anahtar üretildi. .env dosyasına ekleyin.")

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from . import models  # noqa: F401  modeller db.metadata'ya kaydolsun
    from .blueprints.auth import bp as auth_bp
    from .blueprints.chat import bp as chat_bp
    from .blueprints.customer import bp as customer_bp
    from .blueprints.main import bp as main_bp
    from .blueprints.owner_agent import bp as owner_agent_bp
    from .blueprints.owner_api_keys import bp as owner_api_keys_bp
    from .blueprints.owner_business import bp as owner_business_bp
    from .blueprints.owner_conversations import bp as owner_conversations_bp
    from .blueprints.owner_embed import bp as owner_embed_bp
    from .blueprints.owner_eval import bp as owner_eval_bp
    from .blueprints.owner_knowledge import bp as owner_knowledge_bp
    from .blueprints.owner_pricing import bp as owner_pricing_bp
    from .blueprints.owner_tickets import bp as owner_tickets_bp
    from .blueprints.owner_products import bp as owner_products_bp
    from .blueprints.public_api import bp as public_api_bp
    from .cli import register_cli
    from .blueprints.owner_orders import bp as owner_orders_bp
    from .errors import register_error_handlers
    from .security import register_security_headers

    app.register_blueprint(owner_orders_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(customer_bp)
    register_cli(app)
    app.register_blueprint(owner_products_bp)
    app.register_blueprint(owner_business_bp)
    app.register_blueprint(owner_agent_bp)
    app.register_blueprint(owner_embed_bp)
    app.register_blueprint(owner_eval_bp)
    app.register_blueprint(owner_knowledge_bp)
    app.register_blueprint(owner_pricing_bp)
    app.register_blueprint(owner_tickets_bp)
    app.register_blueprint(owner_conversations_bp)
    app.register_blueprint(owner_api_keys_bp)
    app.register_blueprint(public_api_bp)
    app.add_template_filter(tl)
    app.add_template_filter(saat)
    register_error_handlers(app)
    register_security_headers(app)

    return app
