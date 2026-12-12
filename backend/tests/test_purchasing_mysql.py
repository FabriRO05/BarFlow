from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import sessionmaker

from backend.app.models import (
    Bebida, ItemListaCompra, ItemRecepcion, ItemStock, ListaCompra, Local, MovimientoStock, Presentacion,
    RecepcionCompra, Ubicacion, Usuario,
)
from backend.app.repositories.purchasing import PurchasingRepository
from backend.app.services import inventory, purchasing
from backend.app.services.auth import AuthError, utc_now
from test_auth_mysql import check_test_destination, test_engine


PURCHASE_TABLES = (ListaCompra, ItemListaCompra, RecepcionCompra, ItemRecepcion)
CLEANUP_ORDER = (ItemRecepcion, RecepcionCompra, ItemListaCompra, ListaCompra, MovimientoStock,
                 ItemStock, Ubicacion, Presentacion, Bebida, Local)


@pytest.fixture
def committed_purchase(test_engine):
    with test_engine.connect() as connection:
        check_test_destination(connection)
        engines = dict(connection.execute(text(
            "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()",
        )).all())
        if not all(model.__tablename__ in engines for model in PURCHASE_TABLES):
            pytest.skip("La integración de compras requiere la migración 0004 en barflow_test.")
        assert all(engines[model.__tablename__] == "InnoDB" for model in (*PURCHASE_TABLES, MovimientoStock, ItemStock))

    sessions = sessionmaker(test_engine)
    label = "Compras prueba " + uuid4().hex
    local_id = actor = None
    try:
        with sessions.begin() as db:
            local = Local(nombre=label, tipo="privado", creado_en=utc_now())
            email = uuid4().hex + "@example.com"
            user = Usuario(email=email, email_normalizado=email, password_hash="fixture-sin-login",
                           creado_en=utc_now(), actualizado_en=utc_now())
            db.add_all([local, user])
            db.flush()
            local_id, actor = local.id, user.id
            repo = PurchasingRepository(db, local_id)
            drink = inventory.save_drink(repo, {"nombre": "Agua", "categoria": "Agua", "servicio_ml": 250})
            presentation = inventory.save_presentation(repo, {
                "bebida_id": drink["id"], "envase": "Botella", "volumen_ml": 500, "costo": "8.40",
            })
            places = [int(inventory.save_location(repo, {"nombre": name})["id"]) for name in ("Barra", "Depósito")]
            purchase, _ = purchasing.create(repo, actor, {"tipo": "reposicion"}, "crear")
            purchasing.edit(repo, purchase.id, {"revision": 1, "items": [
                {"presentacion_id": presentation["id"], "cantidad_planificada": "5"},
            ]})
            purchasing.activate(repo, purchase.id, {"revision": 2})
            item, = repo.items(purchase.id)
            purchasing.mark_purchased(repo, purchase.id, item.id, actor, {})
            list_id, item_id = purchase.id, item.id

        yield sessions, local_id, actor, list_id, item_id, places
    finally:
        if local_id is not None:
            # Las dos conexiones concurrentes necesitan datos de prueba confirmados y visibles.
            with sessions.begin() as db:
                for model in CLEANUP_ORDER:
                    scope = Local.id == local_id if model is Local else model.local_id == local_id
                    db.execute(delete(model).where(scope))
                db.execute(delete(Usuario).where(Usuario.id == actor))
            with sessions() as db:
                for model in CLEANUP_ORDER:
                    scope = Local.id == local_id if model is Local else model.local_id == local_id
                    assert db.scalar(select(model.id).where(scope).limit(1)) is None
                assert db.get(Usuario, actor) is None


def receipt_line(item, place, count):
    return {"item_lista_id": item, "ubicacion_id": place, "cantidad": count}


@pytest.mark.parametrize("same_key", [False, True])
def test_concurrent_receipts_use_current_stock_and_pending(committed_purchase, same_key):
    sessions, local, actor, list_id, item, places = committed_purchase
    barrier = Barrier(2, timeout=10)

    def deliver(index):
        with sessions.begin() as db:
            connection_id = db.scalar(text("SELECT CONNECTION_ID()"))
            repo = PurchasingRepository(db, local)
            # Fuerza una lectura previa al bloqueo que ve el mismo saldo en ambas transacciones.
            assert repo.receipt_items(list_id) == []
            barrier.wait()
            try:
                row, _, created = purchasing.receive(
                    repo, list_id, actor, False, {"items": [receipt_line(item, places[0], 4)]},
                    "misma" if same_key else f"entrega-{index}",
                )
                return connection_id, row.id, 201 if created else 200
            except AuthError as error:
                return connection_id, None, error.status

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(deliver, (1, 2)))
    assert len({connection for connection, _, _ in results}) == 2
    assert sorted(code for _, _, code in results) == ([200, 201] if same_key else [201, 409])
    if same_key:
        assert results[0][1] == results[1][1]
    with sessions.begin() as db:
        repo = PurchasingRepository(db, local)
        receipt, = repo.receipts(list_id)
        link, = repo.receipt_items(list_id)
        movement, = repo.list(MovimientoStock)
        stock, = repo.list(ItemStock)
        assert link.recepcion_id == receipt.id and link.movimiento_stock_id == movement.id
        assert movement.item_stock_id == stock.id and movement.delta == stock.cantidad == 4
        assert repo.find(ListaCompra, list_id).estado == "activa"


def test_real_receipt_rollback_leaves_no_movements(committed_purchase, monkeypatch):
    sessions, local, actor, list_id, item, places = committed_purchase
    original = purchasing.record_movement

    def fail_second(repo, stock, *args):
        if stock.ubicacion_id == places[1]:
            raise RuntimeError("Falla posterior al primer movimiento")
        return original(repo, stock, *args)

    payload = {"items": [receipt_line(item, place, 2) for place in places]}
    monkeypatch.setattr(purchasing, "record_movement", fail_second)
    with pytest.raises(RuntimeError, match="Falla posterior"), sessions.begin() as db:
        purchasing.receive(PurchasingRepository(db, local), list_id, actor, False, payload, "rollback")
    with sessions.begin() as db:
        repo = PurchasingRepository(db, local)
        assert repo.receipts(list_id) == repo.receipt_items(list_id) == []
        assert repo.list(MovimientoStock) == repo.list(ItemStock) == []
        assert repo.find(ListaCompra, list_id).estado == "activa"
    monkeypatch.setattr(purchasing, "record_movement", original)
    with sessions.begin() as db:
        receipt, rows, created = purchasing.receive(
            PurchasingRepository(db, local), list_id, actor, False, payload, "rollback",
        )
        assert created and len(rows) == 2 and all(row.recepcion_id == receipt.id for row in rows)
