from flask import Flask
from sqlalchemy.orm import sessionmaker

from .config import load_settings
from .controllers.ai import ai_blueprint
from .controllers.auth import auth_blueprint
from .controllers.health import health_blueprint
from .controllers.operations import operations_blueprint
from .database import create_database_engine
from .repositories.health import HealthRepository
from .services.auth_limits import AuthLimiter
from .services.gemini import GeminiClient


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    settings = load_settings()
    app.config.from_mapping(DEBUG=settings.debug, FLASK_PORT=settings.port)

    engine = create_database_engine(settings.database_url)
    app.extensions["health_repository"] = HealthRepository(engine)
    app.extensions["auth_limiter"] = AuthLimiter()
    app.extensions["ai_provider"] = GeminiClient(settings.gemini_api_key, settings.gemini_model)
    app.config.from_mapping(AUTH_ORIGIN=settings.auth_origin, AUTH_CSRF_KEY=settings.auth_csrf_key)
    if (
        engine is not None
        and settings.database_url.database in {"barflow_dev", "barflow_mvp"}
    ):
        app.extensions["auth_sessions"] = sessionmaker(engine)
    app.register_blueprint(health_blueprint)
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(operations_blueprint)
    app.register_blueprint(ai_blueprint)
    return app
