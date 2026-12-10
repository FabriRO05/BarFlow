from flask import Flask

from .config import load_settings
from .controllers.health import health_blueprint
from .database import create_database_engine
from .repositories.health import HealthRepository


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    settings = load_settings()
    app.config.from_mapping(DEBUG=settings.debug, FLASK_PORT=settings.port)

    engine = create_database_engine(settings.database_url)
    app.extensions["health_repository"] = HealthRepository(engine)
    app.register_blueprint(health_blueprint)
    return app
