import logging
import os
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template

from app.config import Config
from app.extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure the CareerGuide Flask application."""
    app_kwargs = {}
    if os.environ.get("VERCEL"):
        app_kwargs["instance_path"] = "/tmp/instance"
    app = Flask(__name__, **app_kwargs)
    app.config.from_object(config_class)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY must be configured before starting CareerGuide.")

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["LOG_FOLDER"], exist_ok=True)
    _configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from app import models
    from app.cli import register_cli
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.employer import employer_bp
    from app.routes.main import main_bp
    from app.routes.student import student_bp

    models.init_app(app)
    from app.routes.applications import applications_bp
    from app.routes.chat import chat_bp
    from app.routes.cv import cv_bp
    from app.routes.notifications import notifications_bp

    for blueprint in (
        main_bp,
        auth_bp,
        student_bp,
        employer_bp,
        admin_bp,
        notifications_bp,
        applications_bp,
        cv_bp,
        chat_bp,
    ):
        app.register_blueprint(blueprint)
    register_cli(app)

    @app.context_processor
    def inject_template_helpers():
        from app.utils.pagination import page_window
        from app.utils.roles import role_label

        from flask_login import current_user

        from app.services.notifications import unread_count
        from app.utils.formatting import salary_range, stipend_text

        def unread_notifications():
            return unread_count(current_user.id) if current_user.is_authenticated else 0

        return {
            "page_window": page_window,
            "role_label": role_label,
            "salary_range": salary_range,
            "stipend_text": stipend_text,
            "unread_notifications": unread_notifications,
        }

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.error("Unhandled server error: %s", error, exc_info=True)
        return render_template("errors/500.html"), 500

    return app


def _configure_logging(app: Flask) -> None:
    """Write application errors to the configured rotating log file."""
    log_path = os.path.join(app.config["LOG_FOLDER"], "app.log")
    if any(
        getattr(handler, "baseFilename", None) == log_path
        for handler in app.logger.handlers
    ):
        return

    handler = RotatingFileHandler(
        log_path,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
