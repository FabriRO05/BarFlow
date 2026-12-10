from traceback import extract_tb

from flask import Blueprint, current_app

from ..services.health import database_available

health_blueprint = Blueprint("health", __name__)


@health_blueprint.get("/health")
def health() -> tuple[dict[str, str], int]:
    try:
        available = database_available(current_app.extensions["health_repository"])
    except Exception as error:
        frame = extract_tb(error.__traceback__)[-1]
        current_app.logger.error(
            "Error inesperado en la comprobación de salud (%s en %s:%s).",
            type(error).__name__,
            frame.name,
            frame.lineno,
        )
        return {"status": "error", "database": "unknown"}, 500

    if not available:
        return {"status": "degraded", "database": "unavailable"}, 503

    return {"status": "ok", "database": "connected"}, 200
