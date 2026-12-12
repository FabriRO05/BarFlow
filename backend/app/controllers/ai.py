from contextlib import contextmanager

from flask import Blueprint, current_app, request
from sqlalchemy.exc import OperationalError

from ..repositories.ai import AiRepository
from ..services import ai_recommendations as recommendations
from ..services.auth import AuthError
from ..services.operational_inputs import MAX_STOCK, ident
from .auth import auth_error, database_error, disable_cache, guard_transport, json_data, unexpected_error
from .operations import local_request, resource_id


ai_blueprint = Blueprint(
    "ai", __name__,
    url_prefix="/api/locals/<int:local_id>/events/<int:event_id>/calculations/<int:version>/ai-suggestions",
)
ai_blueprint.before_request(guard_transport)
ai_blueprint.after_request(disable_cache)
ai_blueprint.register_error_handler(AuthError, auth_error)
ai_blueprint.register_error_handler(OperationalError, database_error)
ai_blueprint.register_error_handler(Exception, unexpected_error)


@contextmanager
def ai_request(local_id, event_id, version):
    with local_request(local_id, owner_only=True) as (operations, actor, _):
        repo = AiRepository(operations.db, local_id)
        calculation = recommendations.calculation_for(repo, resource_id(event_id), resource_id(version, MAX_STOCK))
        yield repo, calculation, actor


@ai_blueprint.get("")
def history(local_id, event_id, version):
    with ai_request(local_id, event_id, version) as (repo, calculation, _):
        limit = ident(request.args.get("limite", "20"), "límite")
        if limit > 50:
            raise AuthError(400, "El límite máximo del historial es 50.")
        before = request.args.get("antes")
        before = ident(before, "cursor") if before is not None else None
        return recommendations.history(repo, calculation, before, limit)


@ai_blueprint.post("")
def create(local_id, event_id, version):
    with ai_request(local_id, event_id, version) as (repo, calculation, actor):
        if json_data():
            raise AuthError(400, "La generación usa exclusivamente la versión seleccionada.")
        provider = current_app.extensions["ai_provider"]
        row, job, created = recommendations.admit(
            repo, calculation, actor, request.headers.get("Idempotency-Key"), provider.model,
        )
        if job is None:
            view = recommendations.detail(repo, calculation, row, lock=True)
            status = 201 if created else 202 if view["estado"] == "pendiente" else 200
            return {"sugerencia": view}, status

    outcome = recommendations.run_provider(provider, job)

    with ai_request(local_id, event_id, version) as (repo, calculation, _):
        row = recommendations.finish(repo, calculation, job.suggestion_id, outcome)
        return {"sugerencia": recommendations.detail(repo, calculation, row, lock=True)}, 201


@ai_blueprint.get("/<int:suggestion_id>")
def detail(local_id, event_id, version, suggestion_id):
    with ai_request(local_id, event_id, version) as (repo, calculation, _):
        row = recommendations.suggestion_for(repo, calculation, resource_id(suggestion_id))
        return {"sugerencia": recommendations.detail(repo, calculation, row)}


@ai_blueprint.post("/<int:suggestion_id>/feedback")
def feedback(local_id, event_id, version, suggestion_id):
    with ai_request(local_id, event_id, version) as (repo, calculation, actor):
        row = recommendations.record_feedback(repo, calculation, resource_id(suggestion_id), actor, json_data())
        return {"feedback": recommendations.feedback_data(row)}, 201
