from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from backend import app as backend
from backend.app.config import Settings
from backend.app.models import (
    Bebida, BebidaBase, CalculoEvento, Evento, ItemStock, Local, MovimientoStock, NecesidadBebida,
    Presentacion, PresentacionBase, Ubicacion,
)
from test_auth_mysql import ORIGIN, check_test_destination, test_engine, verify_no_residue

OPERATIONS_MODELS = (Bebida, Presentacion, Ubicacion, ItemStock, MovimientoStock, Evento, CalculoEvento, NecesidadBebida)
BASE_MODELS = (BebidaBase, PresentacionBase)


def check_operational_schema(connection):
    check_test_destination(connection)
    engines = dict(connection.execute(text(
        "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()"
    )).all())
    names = {model.__tablename__ for model in (*BASE_MODELS, *OPERATIONS_MODELS)}
    if not names.issubset(engines):
        pytest.skip("La integración de 06 y 07 requiere las tablas de 0002 y 0003 en barflow_test.")
    if any(engines[name] != "InnoDB" for name in names):
        pytest.fail("La integración operativa requiere tablas InnoDB.", pytrace=False)


def test_operations_on_mysql_with_rollback(test_engine, monkeypatch):
    monkeypatch.setattr(backend, "load_settings", lambda: Settings(None, False, 5000))
    app = backend.create_app()
    app.config.update(TESTING=True, SERVER_NAME="127.0.0.1:5173", AUTH_ORIGIN=ORIGIN)
    browser = app.test_client()
    marker = uuid4().hex
    credentials = {"email": f"barflow-{marker}@example.com", "password": f"Frase de prueba {marker}"}
    name = "Local de prueba " + marker
    local_id = None
    user_id = None

    def mutate(path, payload=None, method="POST"):
        csrf = browser.get("/api/csrf").json["csrfToken"]
        return browser.open(path, method=method, json=payload, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf})

    try:
        with test_engine.connect() as connection:
            check_operational_schema(connection)
            base_ids = {model: set(connection.scalars(select(model.id))) for model in BASE_MODELS}
            connection.rollback()
            outer = connection.begin()
            app.extensions["auth_sessions"] = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
            try:
                assert mutate("/api/auth/register", credentials).status_code == 202
                login = mutate("/api/auth/login", credentials)
                assert login.status_code == 200
                user_id = int(login.json["user"]["id"])
                created = mutate("/api/locals", {"nombre": name, "tipo": "privado"})
                assert created.status_code == 201
                local_id = int(created.json["local"]["id"])
                base = f"/api/locals/{local_id}"
                imported = mutate(base + "/catalog/import")
                assert imported.status_code == 200 and imported.json["copiadas"]["bebidas"] >= 4
                repeated = mutate(base + "/catalog/import")
                assert repeated.json["copiadas"] == {"bebidas": 0, "presentaciones": 0}

                drink = mutate(base + "/beverages", {"nombre": marker, "categoria": "Agua", "servicio_ml": 200})
                assert drink.status_code == 201
                drink_id = drink.json["bebida"]["id"]
                presentation = mutate(base + "/presentations", {
                    "bebida_id": drink_id, "envase": "Botella", "volumen_ml": 500, "costo": "12.50",
                })
                assert presentation.status_code == 201
                place = mutate(base + "/locations", {"nombre": "Barra"})
                assert place.status_code == 201
                dimensions = {
                    "presentacion_id": presentation.json["presentacion"]["id"],
                    "ubicacion_id": place.json["ubicacion"]["id"],
                }
                assert mutate(base + "/stock/minimum", {**dimensions, "minimo": 2}, method="PUT").status_code == 200
                assert mutate(base + "/movements", {**dimensions, "tipo": "entrada", "cantidad": 3, "motivo": "Conteo"}).status_code == 201
                assert mutate(base + "/movements", {**dimensions, "tipo": "salida", "cantidad": 4, "motivo": "Servicio"}).status_code == 409
                assert mutate(base + "/movements", {**dimensions, "tipo": "salida", "cantidad": 2, "motivo": "Servicio"}).status_code == 201
                assert connection.scalar(select(ItemStock.cantidad).where(ItemStock.local_id == local_id)) == 1
                assert browser.get(base + "/stock").json["existencias"][0]["alerta"] is True
                assert len(browser.get(base + "/movements").json["movimientos"]) == 2

                event = mutate(base + "/events", {
                    "nombre": "Fiesta", "tipo": "Privado", "fecha": "2027-01-01T12:00:00Z",
                    "adultos": 10, "duracion_minutos": 240, "consumo": "normal",
                })
                assert event.status_code == 201
                path = base + "/events/" + event.json["evento"]["id"] + "/calculations"
                calculated = mutate(path, {"distribucion": [{
                    "presentacion_id": dimensions["presentacion_id"], "porcentaje": "100",
                }]})
                assert calculated.status_code == 201
                result = calculated.json["calculo"]["necesidades"][0]
                assert (result["estimada"], result["stock"], result["faltante"]) == ("16", "1", "15")
                adjusted = mutate(path + "/1/adjustments", {"ajustes": [{
                    "presentacion_id": dimensions["presentacion_id"], "cantidad": 20,
                }]})
                assert adjusted.status_code == 201 and adjusted.json["calculo"]["version"] == 2
                assert browser.get(path + "/1").json["calculo"]["necesidades"][0]["ajustada"] is None
            finally:
                if not outer.is_active:
                    pytest.exit("Se perdió la transacción externa de barflow_test.", 1)
                try:
                    if local_id is None:
                        local_id = connection.scalar(select(Local.id).where(Local.nombre == name))
                    outer.rollback()
                    with test_engine.connect() as verification:
                        verify_no_residue(verification, [credentials["email"]], name, [user_id] if user_id else [], local_id, [])
                        if local_id is not None:
                            residual = any(
                                verification.scalar(select(model.id).where(model.local_id == local_id).limit(1)) is not None
                                for model in OPERATIONS_MODELS
                            )
                            if residual:
                                pytest.exit("El rollback dejó filas operativas de prueba en barflow_test.", 1)
                        if any(set(verification.scalars(select(model.id))) != ids for model, ids in base_ids.items()):
                            pytest.exit("El catálogo base cambió después del rollback de prueba.", 1)
                except SQLAlchemyError:
                    pytest.exit("No se pudo confirmar el rollback operativo de barflow_test.", 1)
    except SQLAlchemyError:
        pytest.fail("No se pudo verificar la integración aislada de 06 y 07.", pytrace=False)
