"""Flask application factory for the Exam Seating Arrangement System."""

from __future__ import annotations

from flask import Flask

from app import db
from app.config import Config
from app.routes.api import api_bp
from app.routes.auth import auth_bp
from app.routes.views import views_bp
from app.seed_data import seed_if_empty


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    if app.config.get("AUTO_SEED", False):
        with app.app_context():
            seed_if_empty()

    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.context_processor
    def inject_globals():
        return {"db_backend": app.config.get("ACTIVE_DB_BACKEND", "sqlite")}

    return app


def __getattr__(name: str):
    """Lazily expose a WSGI `app` instance for hosts running `gunicorn app:app`."""
    if name == "app":
        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
