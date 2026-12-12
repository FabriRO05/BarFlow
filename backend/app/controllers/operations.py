from contextlib import contextmanager

from flask import Blueprint, Response, request
from sqlalchemy.exc import OperationalError

from ..models import Evento, ItemStock, Ubicacion
from ..repositories.operations import OperationsRepository
from ..repositories.purchasing import PurchasingRepository
from ..services import events, inventory, purchase_exports, purchasing
from ..services.auth import AuthError
from ..services.operational_inputs import ID_LIMIT, MAX_STOCK, require
from .auth import (
    auth_error, authenticated_request, database_error, disable_cache, guard_transport, json_data, unexpected_error,
)

operations_blueprint = Blueprint("operations", __name__, url_prefix="/api/locals/<int:local_id>")
operations_blueprint.before_request(guard_transport)
operations_blueprint.after_request(disable_cache)
operations_blueprint.register_error_handler(AuthError, auth_error)
operations_blueprint.register_error_handler(OperationalError, database_error)
operations_blueprint.register_error_handler(Exception, unexpected_error)


@contextmanager
def local_request(local_id, *, owner_only=False, purchases=False):
    write = request.method not in ("GET", "HEAD")
    with authenticated_request(write=write) as (auth_repo, session):
        membership = auth_repo.memberships(session.usuario_id, local_id) if 0 < local_id <= ID_LIMIT else []
        if not membership:
            raise AuthError(404, "Local no disponible.")
        owner = membership[0][1] == "dueno"
        if owner_only and not owner:
            raise AuthError(403, "Esta operación requiere el rol de dueño.")
        repository = PurchasingRepository if purchases else OperationsRepository
        yield repository(auth_repo.db, local_id), session.usuario_id, owner


def resource_id(value, maximum=ID_LIMIT):
    if not 0 < value <= maximum:
        raise AuthError(404, "El recurso no está disponible en este local.")
    return value


@operations_blueprint.get("/catalog")
def catalog(local_id):
    with local_request(local_id) as (repo, _, owner):
        return inventory.catalog(repo, owner)


@operations_blueprint.post("/catalog/import")
def import_catalog(local_id):
    with local_request(local_id, owner_only=True) as (repo, _, _):
        return {"copiadas": inventory.import_catalog(repo)}


@operations_blueprint.post("/beverages")
@operations_blueprint.put("/beverages/<int:row_id>")
def beverage(local_id, row_id=None):
    with local_request(local_id, owner_only=True) as (repo, _, _):
        row = inventory.save_drink(repo, json_data(), resource_id(row_id) if row_id is not None else None)
        return {"bebida": row}, 201 if row_id is None else 200


@operations_blueprint.post("/presentations")
@operations_blueprint.put("/presentations/<int:row_id>")
def presentation(local_id, row_id=None):
    with local_request(local_id, owner_only=True) as (repo, _, _):
        row = inventory.save_presentation(repo, json_data(), resource_id(row_id) if row_id is not None else None)
        return {"presentacion": row}, 201 if row_id is None else 200


@operations_blueprint.route("/locations", methods=("GET", "POST"))
@operations_blueprint.put("/locations/<int:row_id>")
def location(local_id, row_id=None):
    with local_request(local_id) as (repo, _, _):
        if request.method in ("GET", "HEAD"):
            return {"ubicaciones": [inventory.location_data(row) for row in repo.list(Ubicacion)]}
        row = inventory.save_location(repo, json_data(), resource_id(row_id) if row_id is not None else None)
        return {"ubicacion": row}, 201 if row_id is None else 200


@operations_blueprint.get("/stock")
def stock(local_id):
    with local_request(local_id) as (repo, _, _):
        return {"existencias": [inventory.stock_data(row) for row in repo.list(ItemStock)]}


@operations_blueprint.put("/stock/minimum")
def stock_minimum(local_id):
    with local_request(local_id) as (repo, _, _):
        return {"existencia": inventory.minimum(repo, json_data())}


@operations_blueprint.route("/movements", methods=("GET", "POST"))
def movements(local_id):
    with local_request(local_id) as (repo, user_id, _):
        if request.method in ("GET", "HEAD"):
            return {"movimientos": [inventory.movement_data(row, item) for row, item in repo.movements()]}
        return inventory.move(repo, user_id, json_data()), 201


@operations_blueprint.route("/events", methods=("GET", "POST"))
@operations_blueprint.route("/events/<int:row_id>", methods=("GET", "PUT"))
def event(local_id, row_id=None):
    writing = request.method not in ("GET", "HEAD")
    with local_request(local_id, owner_only=writing) as (repo, _, _):
        if writing:
            values = events.save_event(repo, json_data(), resource_id(row_id) if row_id is not None else None)
            return {"evento": values}, 201 if row_id is None else 200
        if row_id is None:
            return {"eventos": [events.event_data(row) for row in repo.list(Evento)]}
        return {"evento": events.event_data(require(repo, Evento, resource_id(row_id)))}


@operations_blueprint.route("/events/<int:event_id>/calculations", methods=("GET", "POST"))
def calculations(local_id, event_id):
    writing = request.method == "POST"
    with local_request(local_id, owner_only=writing) as (repo, _, _):
        resource_id(event_id)
        if writing:
            return {"calculo": events.confirm(repo, event_id, json_data())}, 201
        require(repo, Evento, event_id)
        return {"versiones": [events.version_summary(row) for row in repo.calculations(event_id)]}


@operations_blueprint.get("/events/<int:event_id>/calculations/<int:number>")
def calculation(local_id, event_id, number):
    with local_request(local_id) as (repo, _, _):
        return {"calculo": events.get_version(repo, resource_id(event_id), resource_id(number, MAX_STOCK))}


@operations_blueprint.post("/events/<int:event_id>/calculations/<int:number>/adjustments")
def adjust(local_id, event_id, number):
    with local_request(local_id, owner_only=True) as (repo, _, _):
        return {"calculo": events.adjust(repo, resource_id(event_id), resource_id(number, MAX_STOCK), json_data())}, 201


@operations_blueprint.route("/purchase-lists", methods=("GET", "POST"))
def purchase_lists(local_id):
    writing = request.method == "POST"
    with local_request(local_id, owner_only=writing, purchases=True) as (repo, actor, owner):
        if not writing:
            return {"listas": [purchasing.list_summary(row) for row in repo.lists_for_role(owner)]}
        purchase, created = purchasing.create(repo, actor, json_data(), request.headers.get("Idempotency-Key"))
        return purchase_response(repo, purchase), 201 if created else 200


def purchase_response(repo, purchase):
    return {"lista": purchasing.detail(repo, purchase, repo.items(purchase.id, lock=True), True, lock=True)}


@operations_blueprint.route("/purchase-lists/<int:list_id>", methods=("GET", "PATCH"))
def purchase_list(local_id, list_id):
    writing = request.method == "PATCH"
    with local_request(local_id, owner_only=writing, purchases=True) as (repo, _, owner):
        list_id = resource_id(list_id)
        if writing:
            return purchase_response(repo, purchasing.edit(repo, list_id, json_data()))
        purchase, items = purchasing.get_list(repo, list_id, owner)
        return {"lista": purchasing.detail(repo, purchase, items, owner)}


@operations_blueprint.post("/purchase-lists/<int:list_id>/activate")
def activate_purchase(local_id, list_id):
    with local_request(local_id, owner_only=True, purchases=True) as (repo, _, _):
        return purchase_response(repo, purchasing.activate(repo, resource_id(list_id), json_data()))


@operations_blueprint.post("/purchase-lists/<int:list_id>/cancel")
def cancel_purchase(local_id, list_id):
    with local_request(local_id, owner_only=True, purchases=True) as (repo, _, _):
        return purchase_response(repo, purchasing.cancel(repo, resource_id(list_id)))


@operations_blueprint.post("/purchase-lists/<int:list_id>/items/<int:item_id>/purchase")
def mark_purchase(local_id, list_id, item_id):
    with local_request(local_id, owner_only=True, purchases=True) as (repo, actor, _):
        purchase = purchasing.mark_purchased(repo, resource_id(list_id), resource_id(item_id), actor, json_data())
        return purchase_response(repo, purchase)


@operations_blueprint.route("/purchase-lists/<int:list_id>/receipts", methods=("GET", "POST"))
def purchase_receipts(local_id, list_id):
    with local_request(local_id, purchases=True) as (repo, actor, owner):
        list_id = resource_id(list_id)
        if request.method == "POST":
            receipt, rows, created = purchasing.receive(
                repo, list_id, actor, owner, json_data(), request.headers.get("Idempotency-Key"),
            )
            return {"recepcion": purchasing.receipt_data(receipt, rows)}, 201 if created else 200
        purchasing.get_list(repo, list_id, owner)
        rows = repo.receipt_items(list_id)
        return {"recepciones": [purchasing.receipt_data(receipt, rows) for receipt in repo.receipts(list_id)]}


@operations_blueprint.get("/purchase-lists/<int:list_id>/export")
def export_purchase(local_id, list_id):
    with local_request(local_id, owner_only=True, purchases=True) as (repo, _, owner):
        purchase, items = purchasing.get_list(repo, resource_id(list_id), owner)
        export_format = request.args.get("format")
        if export_format not in ("csv", "pdf"):
            raise AuthError(400, "Elegí un formato de exportación válido.")
        detail = purchasing.detail(repo, purchase, items, owner)
        if export_format == "pdf":
            document = purchase_exports.pdf_export(detail, local_id)
            content_type = "application/pdf"
        else:
            document = purchase_exports.csv_export(detail)
            content_type = "text/csv; charset=utf-8"
        return Response(document, content_type=content_type, headers={
            "Content-Disposition": f'attachment; filename="lista-compra-{purchase.id}.{export_format}"',
        })
