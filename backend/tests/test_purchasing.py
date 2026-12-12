import csv
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal
from io import StringIO

import pytest

from backend.app.controllers import operations as controller
from backend.app.models import (
    Bebida, CalculoEvento, ItemListaCompra, ItemRecepcion, ItemStock, ListaCompra, Local, MovimientoStock,
    Presentacion, RecepcionCompra, Ubicacion,
)
from backend.app.services import events, inventory, purchasing
from backend.app.services.auth import AuthError
from test_auth import client_and_repo, csrf_headers, forbid_database, session_fixture
from test_operations import EVENT_DATA, MemoryRepository
from test_purchase_exports import page_streams


class PurchaseMemory(MemoryRepository):
    def items(self, list_id, *, lock=False):
        return [row for row in self.list(ItemListaCompra) if row.lista_id == list_id]

    def receipts(self, list_id):
        return [row for row in self.list(RecepcionCompra) if row.lista_id == list_id]

    def receipt_items(self, list_id, *, lock=False):
        return [row for row in self.list(ItemRecepcion) if row.lista_id == list_id]

    def by_key(self, model, key, *, list_id=None):
        return next((row for row in self.list(model)
                     if row.clave_idempotencia == key and (list_id is None or row.lista_id == list_id)), None)

    def catalog_snapshots(self, ids):
        return {row.id: (row, self.find(Bebida, row.bebida_id)) for row in self.list(Presentacion) if row.id in ids}

    def observed_stock(self, ids=None):
        return [row for row in self.list(ItemStock) if ids is None or row.presentacion_id in ids]

    def calculation_source(self, calculation_id, *, lock=False):
        return self.find(CalculoEvento, calculation_id, lock=lock)

    def lists_for_role(self, owner):
        return [row for row in self.list(ListaCompra) if owner or (
            row.estado in ("activa", "cerrada") and any(item.comprado_en for item in self.items(row.id))
        )]


def catalog(repo, name, cost):
    drink = inventory.save_drink(repo, {"nombre": name, "categoria": "Bebida", "servicio_ml": 250})
    row = inventory.save_presentation(repo, {
        "bebida_id": drink["id"], "envase": "Botella", "volumen_ml": 500, "costo": cost,
    })
    return int(row["id"])


@pytest.fixture
def purchase_repo():
    repo = PurchaseMemory()
    first = catalog(repo, "Agua", "10.25")
    second = catalog(repo, "Gaseosa", "0")
    third = catalog(repo, "Jugo", None)
    first_place = int(inventory.save_location(repo, {"nombre": "Barra"})["id"])
    second_place = int(inventory.save_location(repo, {"nombre": "Depósito"})["id"])
    return repo, first, second, third, first_place, second_place


def ready_list(repo, presentation, count=5, *, title="Reposición"):
    purchase, _ = purchasing.create(repo, 4, {"tipo": "reposicion", "titulo": title}, "crear")
    purchasing.edit(repo, purchase.id, {"revision": 1, "items": [
        {"presentacion_id": presentation, "cantidad_planificada": count},
    ]})
    purchasing.activate(repo, purchase.id, {"revision": 2})
    return purchase, repo.items(purchase.id)[0]


def line(item, location, count):
    return {"item_lista_id": item.id, "ubicacion_id": location, "cantidad": count}


def test_historical_event_uses_exact_version_and_explicit_zero(purchase_repo):
    repo, first, second, _, bar, warehouse = purchase_repo
    event_id = int(events.save_event(repo, EVENT_DATA)["id"])
    events.confirm(repo, event_id, {"distribucion": [
        {"presentacion_id": first, "porcentaje": "50"}, {"presentacion_id": second, "porcentaje": "50"},
    ]})
    events.adjust(repo, event_id, 1, {"ajustes": [{"presentacion_id": first, "cantidad": 0},
                                                {"presentacion_id": second, "cantidad": 7}]})
    events.adjust(repo, event_id, 2, {"ajustes": [{"presentacion_id": second, "cantidad": 9}]})
    repo.stock_item(second, bar).cantidad = 3
    repo.stock_item(second, warehouse).cantidad = 2
    other = PurchaseMemory(8, repo.rows)
    other.stock_item(second, bar).cantidad = 99

    payload = {"tipo": "evento", "evento_id": str(event_id), "version": 2}
    purchase, created = purchasing.create(repo, 4, payload, "historica")
    assert created
    rows = {row.presentacion_id: row for row in repo.items(purchase.id)}
    assert rows[first].cantidad_objetivo == rows[first].cantidad_sugerida == 0
    assert (rows[second].cantidad_objetivo, rows[second].stock_observado, rows[second].cantidad_sugerida) == (7, 5, 2)
    repo.find(Presentacion, first).costo = Decimal("99")
    repo.find(Presentacion, first).envase = "Lata"
    repo.stock_item(second, bar).cantidad = 20
    detail = purchasing.detail(repo, purchase, list(rows.values()), True)
    assert detail["version"] == 2 and detail["evento_id"] == str(event_id)
    assert rows[first].costo_unitario_estimado == Decimal("10.25") and rows[first].envase == "Botella"
    assert rows[second].stock_observado == 5
    assert purchasing.create(repo, 4, payload | {"evento_id": event_id}, "historica") == (purchase, False)
    with pytest.raises(AuthError) as error:
        purchasing.create(repo, 4, payload | {"version": 3}, "historica")
    assert error.value.status == 409


def test_general_sums_each_shortfall_and_distinguishes_missing_and_zero_price(purchase_repo):
    repo, first, second, third, bar, warehouse = purchase_repo
    with_excess = repo.stock_item(first, bar)
    with_excess.cantidad, with_excess.minimo = 10, 4
    repo.stock_item(first, warehouse).minimo = 4
    repo.stock_item(second, warehouse).minimo = 3
    purchase, _ = purchasing.create(repo, 4, {"tipo": "reposicion"}, "general")
    assert purchase.calculo_id is None
    rows = {row.presentacion_id: row for row in repo.items(purchase.id)}
    assert rows[first].stock_observado == 10 and rows[first].cantidad_sugerida == 4
    assert [entry["faltante"] for entry in rows[first].detalle_origen] == [0, 4]
    purchasing.edit(repo, purchase.id, {"revision": 1, "items": [
        {"presentacion_id": third, "cantidad_planificada": "2"},
    ]})
    detail = purchasing.detail(repo, purchase, repo.items(purchase.id), True)
    prices = {row["presentacion_id"]: row["costo_unitario_estimado"] for row in detail["items"]}
    assert prices[str(second)] == "0.00" and prices[str(third)] is None
    assert detail["total_estimado_conocido"] == "41.00" and detail["lineas_sin_precio"] == 1


def test_transitions_cancel_and_revision(purchase_repo):
    repo, first, *_ = purchase_repo
    empty, _ = purchasing.create(repo, 4, {"tipo": "reposicion"}, "vacia")
    with pytest.raises(AuthError) as error:
        purchasing.activate(repo, empty.id, {"revision": 1})
    assert error.value.status == 400
    assert purchasing.cancel(repo, empty.id).estado == "cancelada"

    purchase, item = ready_list(repo, first)
    with pytest.raises(AuthError) as error:
        purchasing.edit(repo, purchase.id, {"revision": 2, "titulo": "Tardío"})
    assert error.value.status == 409
    assert item.cantidad_planificada == 5
    purchasing.mark_purchased(repo, purchase.id, item.id, 4, {"costo_unitario_compra": "0"})
    assert item.costo_unitario_compra == 0 and item.costo_unitario_estimado == Decimal("10.25")
    assert repo.list(ItemStock) == repo.list(MovimientoStock) == []
    with pytest.raises(AuthError) as error:
        purchasing.cancel(repo, purchase.id)
    assert error.value.status == 409


def test_partial_receipts_link_movements_and_replay_after_closing(purchase_repo):
    repo, presentation, _, _, bar, warehouse = purchase_repo
    purchase, item = ready_list(repo, presentation)
    payload = {"items": [line(item, bar, 1), line(item, warehouse, 2)]}
    with pytest.raises(AuthError) as error:
        purchasing.receive(repo, purchase.id, 6, True, payload, "parcial")
    assert error.value.status == 409
    purchasing.mark_purchased(repo, purchase.id, item.id, 4, {})
    first, links, created = purchasing.receive(repo, purchase.id, 6, False, payload, "parcial")
    assert created and purchase.estado == "activa"
    assert first.confirmado_por == 6
    assert {row.ubicacion_nombre for row in links} == {"Barra", "Depósito"}
    for row in links:
        movement = repo.find(MovimientoStock, row.movimiento_stock_id)
        stock = repo.find(ItemStock, movement.item_stock_id)
        assert (stock.presentacion_id, stock.ubicacion_id, movement.tipo, movement.delta) == (
            presentation, row.ubicacion_id, "entrada", row.cantidad,
        )
    overflow = {"items": [line(item, bar, 2), line(item, warehouse, 1)]}
    with pytest.raises(AuthError) as error:
        purchasing.receive(repo, purchase.id, 6, False, overflow, "excede")
    assert error.value.status == 409
    assert len(repo.receipts(purchase.id)) == 1 and len(repo.list(MovimientoStock)) == 2
    purchasing.receive(repo, purchase.id, 6, False, {"items": [line(item, bar, 2)]}, "final")
    assert purchase.estado == "cerrada"
    replay, _, created = purchasing.receive(repo, purchase.id, 6, False, {"items": payload["items"][::-1]}, "parcial")
    assert replay is first and not created
    with pytest.raises(AuthError) as error:
        purchasing.receive(repo, purchase.id, 6, False, overflow, "parcial")
    assert error.value.status == 409
    assert sum(row.cantidad for row in repo.list(ItemStock)) == 5


@pytest.fixture
def http(client_and_repo, purchase_repo, monkeypatch):
    client, auth = client_and_repo
    repo = purchase_repo[0]
    identity = {"role": "dueno"}
    auth.db = object()
    session_fixture(client, auth)
    auth.memberships.side_effect = lambda user, local_id: [
        (Local(id=local_id, nombre="Local", tipo="privado"), identity["role"]),
    ] if local_id in (7, 8) else []
    monkeypatch.setattr(controller, "PurchasingRepository",
                        lambda database, local_id: repo if local_id == 7 else PurchaseMemory(local_id, repo.rows))

    @contextmanager
    def begin():
        saved = deepcopy(repo.rows)
        try:
            yield object()
        except BaseException:
            repo.rows.clear()
            repo.rows.update(saved)
            raise

    client.application.extensions["auth_sessions"].begin = begin
    return client, identity


def test_permissions_exports_local_scope_and_rollback(purchase_repo, http, monkeypatch):
    repo, presentation, _, _, bar, warehouse = purchase_repo
    client, identity = http
    purchase, item = ready_list(repo, presentation, title='=SUMA(1,2) "evento"')
    path = f"/api/locals/7/purchase-lists/{purchase.id}"
    headers = csrf_headers(client)
    assert client.get(path.replace("/7/", "/8/")).status_code == 404
    assert client.post(path + f"/items/{item.id}/purchase", json={}).status_code == 403
    assert client.post(path + f"/items/{item.id}/purchase", headers=headers, json={}).status_code == 200
    repo.find(Presentacion, presentation).costo = Decimal("99.00")
    document = client.get(path + "/export?format=csv")
    assert document.status_code == 200 and document.mimetype == "text/csv"
    assert document.headers["Cache-Control"] == "no-store" and document.headers["Content-Disposition"].startswith("attachment;")
    rows = list(csv.reader(StringIO(document.get_data(as_text=True))))
    assert rows[0][2] == "'=SUMA(1,2) \"evento\"" and rows[-1][-3] == "10.25"
    pdf_path = path + "/export?format=pdf"
    pdf = client.get(pdf_path)
    assert pdf.status_code == 200 and pdf.content_type == "application/pdf"
    assert pdf.headers["Content-Disposition"] == f'attachment; filename="lista-compra-{purchase.id}.pdf"'
    assert pdf.headers["Cache-Control"] == "no-store"
    page, = page_streams(pdf.get_data())
    assert b"ARS 10,25" in page and b"ARS 51,25" in page and b"99,00" not in page
    assert client.get(pdf_path.replace("/7/", "/8/")).status_code == 404

    identity["role"] = "encargado"
    result = client.get(path)
    assert result.status_code == 200
    text = result.get_data(as_text=True)
    assert all(field not in text for field in ("moneda", "costo", "precio", "subtotal", "total_estimado"))
    assert client.get(path + "/export?format=csv").status_code == 403
    forbidden = client.get(pdf_path)
    assert forbidden.status_code == 403 and forbidden.is_json
    assert client.patch(path, headers=headers, json={}).status_code == 403
    assert client.post(path + "/cancel", headers=headers, json={}).status_code == 403

    original = purchasing.record_movement

    def fail_second(repo, stock, *args):
        if stock.ubicacion_id == warehouse:
            raise AuthError(409, "Falla de prueba")
        return original(repo, stock, *args)

    payload = {"items": [line(item, bar, 2), line(item, warehouse, 1)]}
    assert client.post(path + "/receipts", headers=headers, json=payload).status_code == 400
    monkeypatch.setattr(purchasing, "record_movement", fail_second)
    keyed = headers | {"Idempotency-Key": "entrega"}
    assert client.post(path + "/receipts", headers=keyed, json=payload).status_code == 409
    assert not repo.receipts(purchase.id) and not repo.receipt_items(purchase.id)
    assert not repo.list(ItemStock) and not repo.list(MovimientoStock)
    assert repo.find(ListaCompra, purchase.id).estado == "activa"
    monkeypatch.setattr(purchasing, "record_movement", original)
    response = client.post(path + "/receipts", headers=keyed, json=payload)
    replay = client.post(path + "/receipts", headers=keyed, json=payload)
    assert response.status_code == 201 and replay.status_code == 200
    assert response.json == replay.json
    assert len(repo.list(MovimientoStock)) == 2
    assert client.get(path + "/receipts").json == {"recepciones": [response.json["recepcion"]]}


def test_creation_requires_key_and_role_and_does_not_duplicate(purchase_repo, http):
    client, identity = http
    path = "/api/locals/7/purchase-lists"
    payload = {"tipo": "reposicion"}
    headers = csrf_headers(client)
    assert client.post(path, headers=headers, json=payload).status_code == 400
    keyed = headers | {"Idempotency-Key": "creacion"}
    created = client.post(path, headers=keyed, json=payload)
    replay = client.post(path, headers=keyed, json=payload)
    assert (created.status_code, replay.status_code, created.json == replay.json) == (201, 200, True)
    assert client.post(path, headers=keyed, json=payload | {"titulo": "Otro"}).status_code == 409
    identity["role"] = "encargado"
    assert client.get(path).json == {"listas": []}
    assert client.get(path + "/" + created.json["lista"]["id"]).status_code == 404
    assert client.post(path, headers=keyed, json=payload).status_code == 403
