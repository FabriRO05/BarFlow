from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier, Lock
from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import mysql

from backend.app.controllers import operations as controller
from backend.app.models import (
    Bebida, BebidaBase, CalculoEvento, Evento, ItemStock, Local, MovimientoStock, NecesidadBebida,
    Presentacion, PresentacionBase, Ubicacion,
)
from backend.app.repositories.operations import OperationsRepository
from backend.app.services import events, inventory
from backend.app.services.auth import AuthError
from backend.app.services.calculation import CalculoClasico, Portion
from test_auth import ORIGIN, client_and_repo, csrf_headers, forbid_database, session_fixture


class MemoryRepository:
    def __init__(self, local_id=7, store=None):
        self.local_id = local_id
        self.rows = {} if store is None else store

    def add(self, row):
        collection = self.rows.setdefault(type(row), [])
        if row.id is None:
            row.id = len(collection) + 1
            collection.append(row)
        return row

    def list(self, model):
        return [row for row in self.rows.get(model, []) if row.local_id == self.local_id]

    def find(self, model, row_id, *, lock=False):
        return next((row for row in self.list(model) if row.id == row_id), None)

    def lock_local(self):
        pass

    def presentation_in_use(self, presentation_id, beverage_id):
        return any(row.presentacion_id == presentation_id for row in self.list(ItemStock)) or any(
            (row.presentacion_id, row.bebida_id) == (presentation_id, beverage_id)
            for row in self.list(NecesidadBebida)
        )

    def stock_item(self, presentation_id, location_id):
        row = next(
            (row for row in self.list(ItemStock) if (row.presentacion_id, row.ubicacion_id) == (presentation_id, location_id)),
            None,
        )
        if row is None:
            row = self.add(ItemStock(
                local_id=self.local_id, presentacion_id=presentation_id, ubicacion_id=location_id, cantidad=0, minimo=0,
            ))
        return row

    def stock_totals(self, ids):
        return {
            identifier: sum(item.cantidad for item in self.list(ItemStock) if item.presentacion_id == identifier)
            for identifier in ids
        }

    def seed_base(self, beverages, formats):
        for model, values in ((BebidaBase, beverages), (PresentacionBase, formats)):
            for row in values:
                if not any(all(getattr(existing, key) == value for key, value in row.items())
                           for existing in self.rows.get(model, [])):
                    self.add(model(**row))

    def base_catalog(self):
        return self.rows.get(BebidaBase, []), self.rows.get(PresentacionBase, [])

    def copied_catalog(self):
        return self.list(Bebida), self.list(Presentacion)

    def calculation(self, event_id, version, *, lock=False):
        return next((row for row in self.list(CalculoEvento) if (row.evento_id, row.version) == (event_id, version)), None)

    def needs(self, calculation_id, *, lock=False):
        return [row for row in self.list(NecesidadBebida) if row.calculo_id == calculation_id]


@pytest.fixture
def prepared():
    repo = MemoryRepository()
    drink = inventory.save_drink(repo, {
        "nombre": "Ginebra", "categoria": "Destilado", "grado_alcoholico": "40", "servicio_ml": 75,
    })
    presentation = inventory.save_presentation(repo, {
        "bebida_id": drink["id"], "envase": "Botella", "volumen_ml": 750, "costo": "123.45",
    })
    place = inventory.save_location(repo, {"nombre": "Barra"})
    return repo, {"presentacion_id": presentation["id"], "ubicacion_id": place["id"]}


def test_local_copy_is_idempotent_and_independent():
    first = MemoryRepository()
    second = MemoryRepository(8, first.rows)
    assert inventory.import_catalog(first) == {"bebidas": 4, "presentaciones": 4}
    assert inventory.import_catalog(second) == {"bebidas": 4, "presentaciones": 4}
    row = first.list(Bebida)[0]
    inventory.save_drink(first, {"nombre": "Agua del local", "categoria": "Agua"}, row.id)
    assert inventory.import_catalog(first) == {"bebidas": 0, "presentaciones": 0}
    assert first.list(Bebida)[0].nombre == "Agua del local"
    assert second.list(Bebida)[0].nombre == "Agua"
    assert second.list(Presentacion)[0].id != first.list(Presentacion)[0].id


@pytest.mark.parametrize("change", [{"volumen_ml": 0}, {"costo": "-1.00"}, {"costo": "1.234"}, {"envase": ""}])
def test_presentations_reject_invalid_fields(prepared, change):
    repo, _ = prepared
    with pytest.raises(AuthError) as caught:
        inventory.save_presentation(repo, {
            "bebida_id": repo.list(Bebida)[0].id, "envase": "Botella", "volumen_ml": 100, **change,
        })
    assert caught.value.status == 400


@pytest.mark.parametrize("reference", ["stock", "zero_stock", "movement", "calculation"])
def test_referenced_volume_is_protected_but_other_edits_and_creation_are_allowed(prepared, reference):
    repo, ids = prepared
    presentation_id = int(ids["presentacion_id"])
    if reference in ("stock", "movement"):
        inventory.move(repo, 7, {**ids, "tipo": "entrada", "cantidad": 1, "motivo": "Conteo"})
        if reference == "movement":
            inventory.move(repo, 7, {**ids, "tipo": "salida", "cantidad": 1, "motivo": "Servicio"})
    if reference == "zero_stock":
        inventory.minimum(repo, {**ids, "minimo": 3})
        assert not repo.list(MovimientoStock)
    if reference == "calculation":
        event_id = int(events.save_event(repo, EVENT_DATA)["id"])
        events.confirm(repo, event_id, {"distribucion": [{
            "presentacion_id": presentation_id, "porcentaje": "100",
        }]})
        assert not repo.list(ItemStock)

    fields = {"envase": "Botella de vidrio", "volumen_ml": 500, "costo": "80.50"}
    with pytest.raises(AuthError) as caught:
        inventory.save_presentation(repo, fields, presentation_id)
    assert caught.value.status == 409
    original = repo.find(Presentacion, presentation_id)
    assert (original.volumen_ml, original.envase, original.costo) == (750, "Botella", Decimal("123.45"))

    updated = inventory.save_presentation(repo, {**fields, "volumen_ml": 750}, presentation_id)
    assert (updated["envase"], updated["costo"], updated["volumen_ml"]) == ("Botella de vidrio", "80.50", 750)
    created = inventory.save_presentation(repo, {**fields, "bebida_id": original.bebida_id})
    assert created["id"] != ids["presentacion_id"]
    assert created["volumen_ml"] == 500


def test_unused_volume_can_be_edited_even_if_another_presentation_has_stock(prepared):
    repo, ids = prepared
    inventory.minimum(repo, {**ids, "minimo": 2})
    fields = {"envase": "Lata", "volumen_ml": 500, "bebida_id": repo.list(Bebida)[0].id}
    created = inventory.save_presentation(repo, fields)
    updated = inventory.save_presentation(repo, {**fields, "volumen_ml": 473}, int(created["id"]))
    assert updated["volumen_ml"] == 473
    assert repo.find(Presentacion, int(ids["presentacion_id"])).volumen_ml == 750


def test_stock_tracks_alerts_and_audits_entries_exits_and_adjustments(prepared):
    repo, ids = prepared
    assert inventory.minimum(repo, {**ids, "minimo": 3})["alerta"] is True

    for movement, delta, balance in (("entrada", 5, 5), ("salida", 3, 2), ("ajuste", -2, 0), ("ajuste", 3, 3)):
        result = inventory.move(repo, user_id=92, data={**ids, "tipo": movement, "cantidad": delta, "motivo": "Conteo"})
        assert result["existencia"]["cantidad"] == balance
        assert result["existencia"]["alerta"] == (balance < 3)
        audit = result["movimiento"]
        assert (audit["usuario_id"], audit["motivo"], audit["presentacion_id"], audit["ubicacion_id"]) == (
            "92", "Conteo", ids["presentacion_id"], ids["ubicacion_id"],
        )
        assert audit["anterior"] + audit["delta"] == audit["resultante"] == balance
        assert audit["creado_en"].endswith("+00:00")

    with pytest.raises(AuthError) as caught:
        inventory.move(repo, 92, {**ids, "tipo": "salida", "cantidad": 4, "motivo": "Conteo"})
    assert caught.value.status == 409
    assert repo.list(ItemStock)[0].cantidad == 3
    assert len(repo.list(MovimientoStock)) == 4


def test_no_inventory_write_with_resources_from_another_local(prepared):
    repo, ids = prepared
    other = MemoryRepository(8, repo.rows)
    with pytest.raises(AuthError) as caught:
        inventory.move(other, 92, {**ids, "tipo": "entrada", "cantidad": 1, "motivo": "Conteo"})
    assert caught.value.status == 404
    assert not other.list(ItemStock)


def test_two_concurrent_exits_cannot_overdraw(prepared, monkeypatch):
    repo, ids = prepared
    inventory.move(repo, 1, {**ids, "tipo": "entrada", "cantidad": 5, "motivo": "Inicial"})
    lock = Lock()
    start = Barrier(2)
    monkeypatch.setattr(repo, "lock_local", lock.acquire)

    def attempt(user_id):
        start.wait(timeout=5)
        try:
            inventory.move(repo, user_id, {**ids, "tipo": "salida", "cantidad": 4, "motivo": "Servicio"})
            return 201
        except AuthError as error:
            return error.status
        finally:
            lock.release()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, [2, 3])) == [201, 409]
    assert repo.list(ItemStock)[0].cantidad == 1
    assert len(repo.list(MovimientoStock)) == 2


def test_repository_locks_local_and_scopes_stock_in_mysql_sql():
    database = Mock()
    repo = OperationsRepository(database, 7)
    repo.lock_local()
    local = database.execute.call_args.args[0].compile(dialect=mysql.dialect())
    assert str(local).endswith("FOR UPDATE")
    repo.stock_item(1, 2)
    create_stock = database.execute.call_args.args[0].compile(dialect=mysql.dialect())
    assert "ON DUPLICATE KEY UPDATE id = item_stock.id" in str(create_stock)
    statement = database.scalars.call_args.args[0].compile(dialect=mysql.dialect())
    assert str(statement).endswith("FOR UPDATE")
    assert "item_stock.local_id = %s" in str(statement)
    assert set(statement.params.values()) == {1, 2, 7}


def test_repository_checks_current_scoped_stock_and_historic_needs():
    database = Mock()
    database.scalar.side_effect = [None, 1]
    repo = OperationsRepository(database, 7)
    assert repo.presentation_in_use(13, 9)
    stock, needs = [
        call.args[0].compile(dialect=mysql.dialect()) for call in database.scalar.call_args_list
    ]
    assert "item_stock.local_id = %s AND item_stock.presentacion_id = %s" in str(stock)
    assert "necesidad_bebida.local_id = %s AND necesidad_bebida.bebida_id = %s" in str(needs)
    assert "necesidad_bebida.presentacion_id = %s" in str(needs)
    assert all(str(statement).endswith("LOCK IN SHARE MODE") for statement in (stock, needs))
    assert {7, 13} <= set(stock.params.values())
    assert {7, 9, 13} <= set(needs.params.values())


@pytest.mark.parametrize(("mode", "minutes", "expected", "factor"), [
    ("conservador", 240, 30, "1"), ("normal", 240, 40, "1"), ("generoso", 240, 50, "1"),
    ("normal", 60, 20, "1/2"), ("normal", 600, 60, "3/2"), ("normal", 300, 50, "5/4"),
])
def test_classic_modes_and_duration_bounds(mode, minutes, expected, factor):
    result = CalculoClasico().calculate(10, minutes, mode, [Portion(1, Decimal("100"), 100, 750)])
    assert result.units == expected
    assert str(result.duration_factor) == factor
    assert result.estimates[1].milliliters == expected * 100
    assert result.estimates[1].containers == (expected * 100 + 749) // 750


def test_largest_remainders_preserve_total_and_break_ties_by_beverage_id():
    portions = [Portion(9, Decimal("50"), 50, 750), Portion(7, Decimal("50"), 45, 700)]
    result = CalculoClasico().calculate(1, 240, "conservador", portions)
    assert result.units == 3
    assert [result.estimates[key].units for key in (7, 9)] == [2, 1]
    assert result.estimates[7].milliliters == 90
    assert result.estimates[7].containers == 1
    assert CalculoClasico().calculate(1, 120, "conservador", portions).units == 2


EVENT_DATA = {
    "nombre": "Fiesta", "tipo": "Privado", "fecha": "2027-01-01T21:00:00-03:00",
    "adultos": 10, "duracion_minutos": 240, "consumo": "normal",
}


@pytest.mark.parametrize(("name", "grade", "serving"), [("Vino", "12.50", 150), ("Cerveza", "5.00", 330)])
def test_wine_and_beer_served_as_beverages_use_their_configured_volume(name, grade, serving):
    repo = MemoryRepository()
    drink = inventory.save_drink(repo, {
        "nombre": name, "categoria": name, "grado_alcoholico": grade, "servicio_ml": serving,
    })
    presentation = inventory.save_presentation(repo, {"bebida_id": drink["id"], "envase": "Botella", "volumen_ml": 750})
    event_id = int(events.save_event(repo, EVENT_DATA)["id"])
    result = events.confirm(repo, event_id, {"distribucion": [{
        "presentacion_id": presentation["id"], "porcentaje": "100",
    }]})
    [need] = result["necesidades"]
    assert (need["modo_servicio"], need["servicio_ml"], need["volumen_total_ml"]) == (
        "porcion", serving, str(serving * 40),
    )


@pytest.mark.parametrize("extra", [{}, {"trago_ml": 60}])
def test_api_rejects_new_cocktail_calculations(client_and_repo, prepared, monkeypatch, extra):
    client, authorization = client_and_repo
    repo, dimensions = prepared
    authorization.db = Mock()
    session_fixture(client, authorization)
    authorization.memberships.return_value = [(Local(id=7, nombre="Bar", tipo="privado"), "dueno")]
    monkeypatch.setattr(controller, "OperationsRepository", lambda database, local_id: repo)
    event = events.save_event(repo, EVENT_DATA)
    path = f"/api/locals/7/events/{event['id']}/calculations"
    response = client.post(path, headers=csrf_headers(client), json={"distribucion": [{
        "presentacion_id": dimensions["presentacion_id"], "porcentaje": "100", "modo_servicio": "trago", **extra,
    }]})
    assert response.status_code == 400
    assert response.json["error"] == "El modo trago está deshabilitado. Usá el modo porción."
    assert not repo.list(CalculoEvento)
    assert not repo.list(NecesidadBebida)
    assert repo.find(Evento, int(event["id"])).ultima_version == 0


def test_historical_cocktail_version_is_preserved_when_a_portion_is_confirmed(prepared, monkeypatch):
    repo, dimensions = prepared
    event_id = int(events.save_event(repo, EVENT_DATA)["id"])
    distribution = {"presentacion_id": dimensions["presentacion_id"], "porcentaje": "100"}
    # Genera una versión con el comportamiento anterior solo dentro del repositorio simulado.
    with monkeypatch.context() as legacy:
        legacy.setattr(events, "COCKTAIL_MODE_ENABLED", True)
        historical = events.confirm(repo, event_id, {"distribucion": [{**distribution, "modo_servicio": "trago"}]})

    [saved] = historical["necesidades"]
    assert (historical["version"], saved["modo_servicio"], saved["servicio_ml"], saved["estimada"]) == (1, "trago", 45, "3")
    new = events.confirm(repo, event_id, {"distribucion": [{**distribution, "modo_servicio": "porcion"}]})
    [need] = new["necesidades"]
    assert (new["version"], need["modo_servicio"], need["servicio_ml"], need["estimada"]) == (2, "porcion", 75, "4")
    assert events.get_version(repo, event_id, 1) == historical


def test_event_draft_calculation_and_manual_adjustments_keep_history(prepared):
    repo, dimensions = prepared
    event = events.save_event(repo, EVENT_DATA)
    event_id = int(event["id"])
    assert event["estado"] == "borrador"
    assert event["fecha"] == "2027-01-02T00:00:00.000+00:00"
    assert event["version_vigente"] is None
    assert not repo.list(NecesidadBebida)
    inventory.move(repo, 7, {**dimensions, "tipo": "entrada", "cantidad": 1, "motivo": "Conteo"})
    payload = {"distribucion": [{
        "presentacion_id": dimensions["presentacion_id"], "porcentaje": "100.00", "modo_servicio": "porcion",
    }]}
    first = events.confirm(repo, event_id, payload)
    [need] = first["necesidades"]
    assert (need["servicio_ml"], need["estimada"], need["faltante"]) == (75, "4", "3")
    second = events.adjust(repo, event_id, 1, {"ajustes": [{
        "presentacion_id": dimensions["presentacion_id"], "cantidad": 6,
    }]})
    assert (second["version"], second["necesidades"][0]["ajustada"], second["necesidades"][0]["faltante"]) == (2, "6", "5")

    inventory.save_drink(repo, {"nombre": "Otro nombre", "categoria": "Destilado", "servicio_ml": 50}, 1)
    events.save_event(repo, {**EVENT_DATA, "adultos": 15}, event_id)
    assert events.get_version(repo, event_id, 1) == first
    assert repo.find(Evento, event_id).ultima_version == 2
    assert repo.list(ItemStock)[0].cantidad == 1
    with pytest.raises(AuthError) as caught:
        events.adjust(repo, event_id, 1, {"ajustes": []})
    assert caught.value.status == 409


@pytest.mark.parametrize("kind", ["incomplete", "negative", "repeated", "no_service", "foreign"])
def test_invalid_distributions_never_create_versions(prepared, kind):
    repo, dimensions = prepared
    event_id = int(events.save_event(repo, EVENT_DATA)["id"])
    base = {"presentacion_id": dimensions["presentacion_id"], "porcentaje": "100"}
    data = [base]
    if kind == "incomplete":
        data = [{**base, "porcentaje": "99.99"}]
    if kind == "negative":
        data = [{**base, "porcentaje": "-1"}]
    if kind == "repeated":
        data = [{**base, "porcentaje": "50"}] * 2
    if kind == "no_service":
        repo.list(Bebida)[0].servicio_ml = None
    if kind == "foreign":
        data = [{**base, "presentacion_id": 500}]
    with pytest.raises(AuthError) as error:
        events.confirm(repo, event_id, {"distribucion": data})
    assert error.value.status == (404 if kind == "foreign" else 400)
    assert not repo.list(CalculoEvento)


def test_http_permissions_cost_filtering_and_csrf(client_and_repo, prepared, monkeypatch):
    client, authorization = client_and_repo
    repo, _ = prepared
    authorization.db = Mock()
    session_fixture(client, authorization)
    local = Local(id=7, nombre="Bar", tipo="privado")
    role = "encargado"
    authorization.memberships.side_effect = lambda user, local_id: [(local, role)] if local_id == 7 else []
    monkeypatch.setattr(controller, "OperationsRepository", lambda database, local_id: repo)
    base = "/api/locals/7"
    assert "costo" not in client.get(base + "/catalog").json["presentaciones"][0]
    assert client.get("/api/locals/8/catalog").status_code == 404
    headers = csrf_headers(client)
    for path in ("/beverages", "/presentations", "/catalog/import", "/events", "/events/1/calculations"):
        assert client.post(base + path, headers=headers, json={}).status_code == 403
    assert client.post(base + "/locations", headers={"Origin": ORIGIN}, json={"nombre": "Cámara"}).status_code == 403
    assert client.post(base + "/locations", headers=headers, json={"nombre": "Cámara"}).status_code == 201
    role = "dueno"
    assert client.get(base + "/catalog").json["presentaciones"][0]["costo"] == "123.45"
    assert client.post(base + "/events", headers=headers, json=EVENT_DATA).status_code == 201


def test_cost_updates_preserve_decimal_value_and_hide_it_from_employee(client_and_repo, prepared, monkeypatch):
    client, authorization = client_and_repo
    repo, ids = prepared
    authorization.db = Mock()
    session_fixture(client, authorization)
    local = Local(id=7, nombre="Bar", tipo="privado")
    authorization.memberships.return_value = [(local, "dueno")]
    monkeypatch.setattr(controller, "OperationsRepository", lambda database, local_id: repo)
    collection = "/api/locals/7/presentations"
    catalog_url = "/api/locals/7/catalog"
    headers = csrf_headers(client)
    fields = {"envase": "Lata", "volumen_ml": 330}
    bebida_id = str(repo.find(Presentacion, int(ids["presentacion_id"])).bebida_id)

    response = client.post(collection, headers=headers, json={**fields, "bebida_id": bebida_id, "costo": "12.25"})
    assert response.status_code == 201
    created = response.json["presentacion"]
    assert created["costo"] == "12.25"
    presentation = repo.find(Presentacion, int(created["id"]))
    assert presentation.costo == Decimal("12.25")

    path = f"{collection}/{created['id']}"
    for value, expected in (("39.95", Decimal("39.95")), ("0.00", Decimal("0.00")), ("", None)):
        response = client.put(path, headers=headers, json={**fields, "costo": value})
        assert response.status_code == 200
        loaded = next(row for row in client.get(catalog_url).json["presentaciones"] if row["id"] == created["id"])
        assert presentation.costo == expected
        assert loaded["costo"] == (value if expected is not None else None)

    authorization.memberships.return_value = [(local, "encargado")]
    assert client.put(path, headers=headers, json={**fields, "costo": "15.00"}).status_code == 403
    assert presentation.costo is None
    assert all("costo" not in row for row in client.get(catalog_url).json["presentaciones"])


def test_first_movement_creates_stock_and_rejects_an_excess_exit(client_and_repo, prepared, monkeypatch):
    client, authorization = client_and_repo
    repo, ids = prepared
    authorization.db = Mock()
    session_fixture(client, authorization)
    authorization.memberships.return_value = [(Local(id=7, nombre="Bar", tipo="privado"), "dueno")]
    monkeypatch.setattr(controller, "OperationsRepository", lambda database, local_id: repo)
    base = "/api/locals/7"
    headers = csrf_headers(client)
    assert client.get(base + "/stock").json == {"existencias": []}
    movement = client.post(base + "/movements", headers=headers,
                           json={**ids, "tipo": "entrada", "cantidad": 3, "motivo": "Primera entrada"})
    assert movement.status_code == 201
    assert movement.json["existencia"]["cantidad"] == 3
    assert movement.json["movimiento"]["anterior"] == 0
    assert movement.json["movimiento"]["resultante"] == 3
    assert movement.json["movimiento"]["usuario_id"] == "4"

    excess = client.post(base + "/movements", headers=headers,
                         json={**ids, "tipo": "salida", "cantidad": 4, "motivo": "Servicio"})
    assert excess.status_code == 409
    assert client.get(base + "/stock").json["existencias"][0]["cantidad"] == 3
    assert len(repo.list(MovimientoStock)) == 1


def test_owner_cannot_bypass_volume_lock_via_presentation_endpoint(client_and_repo, prepared, monkeypatch):
    client, authorization = client_and_repo
    repo, ids = prepared
    authorization.db = Mock()
    session_fixture(client, authorization)
    authorization.memberships.return_value = [(Local(id=7, nombre="Bar", tipo="privado"), "dueno")]
    monkeypatch.setattr(controller, "OperationsRepository", lambda database, local_id: repo)
    path = "/api/locals/7/presentations/" + ids["presentacion_id"]
    inventory.minimum(repo, {**ids, "minimo": 2})
    headers = csrf_headers(client)
    fields = {"envase": "Botella", "volumen_ml": 500, "costo": "20.00"}
    rejected = client.put(path, headers=headers, json=fields)
    assert rejected.status_code == 409
    assert "Creá una nueva" in rejected.json["error"]
    accepted = client.put(path, headers=headers, json={**fields, "volumen_ml": 750})
    assert accepted.status_code == 200
    assert accepted.json["presentacion"]["costo"] == "20.00"
