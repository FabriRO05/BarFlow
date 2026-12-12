from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from ..models import (
    Bebida, BebidaBase, CalculoEvento, ItemListaCompra, ItemStock, Local, MovimientoStock, NecesidadBebida, Presentacion, PresentacionBase,
)


class OperationsRepository:
    def __init__(self, db: Session, local_id: int):
        self.db = db
        self.local_id = local_id

    def scoped(self, model):
        return select(model).where(model.local_id == self.local_id)

    def find(self, model, row_id: int, *, lock: bool = False):
        statement = self.scoped(model).where(model.id == row_id)
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(statement)

    def list(self, model):
        return list(self.db.scalars(self.scoped(model).order_by(model.id)))

    def add(self, row):
        self.db.add(row)
        self.db.flush()
        return row

    def lock_local(self):
        self.db.execute(select(Local.id).where(Local.id == self.local_id).with_for_update()).scalar_one()

    def seed_base(self, beverages, formats):
        for model, rows in ((BebidaBase, beverages), (PresentacionBase, formats)):
            if rows:
                statement = insert(model).values(rows)
                self.db.execute(statement.on_duplicate_key_update(id=model.id))

    def base_catalog(self):
        # Lectura actual de la semilla y de cualquier catálogo base preexistente.
        drinks = self.db.scalars(select(BebidaBase).order_by(BebidaBase.id).with_for_update()).all()
        formats = self.db.scalars(select(PresentacionBase).order_by(PresentacionBase.id).with_for_update()).all()
        return drinks, formats

    def copied_catalog(self):
        return tuple(
            list(self.db.scalars(self.scoped(model).with_for_update())) for model in (Bebida, Presentacion)
        )

    def presentation_in_use(self, presentation_id, beverage_id):
        # Un movimiento siempre referencia una fila de ItemStock.
        stock = select(ItemStock.id).where(
            ItemStock.local_id == self.local_id, ItemStock.presentacion_id == presentation_id
        )
        needs = select(NecesidadBebida.id).where(
            NecesidadBebida.local_id == self.local_id, NecesidadBebida.bebida_id == beverage_id,
            NecesidadBebida.presentacion_id == presentation_id,
        )
        purchases = self.scoped(ItemListaCompra).where(ItemListaCompra.presentacion_id == presentation_id)
        for statement in (stock, needs, purchases):
            # La consulta de membresía puede haber establecido una vista anterior al bloqueo del local.
            if self.db.scalar(statement.limit(1).with_for_update(read=True)) is not None:
                return True
        return False

    def stock_item(self, presentation_id, location_id):
        insert_item = insert(ItemStock).values(
            local_id=self.local_id, presentacion_id=presentation_id, ubicacion_id=location_id, cantidad=0, minimo=0
        )
        self.db.execute(insert_item.on_duplicate_key_update(id=ItemStock.id))
        statement = self.scoped(ItemStock).where(
            ItemStock.presentacion_id == presentation_id, ItemStock.ubicacion_id == location_id
        )
        return self.db.scalars(statement.with_for_update().execution_options(populate_existing=True)).one()

    def stock_totals(self, presentation_ids):
        if not presentation_ids:
            return {}
        statement = (
            select(ItemStock.presentacion_id, func.sum(ItemStock.cantidad))
            .where(ItemStock.local_id == self.local_id, ItemStock.presentacion_id.in_(presentation_ids))
            .group_by(ItemStock.presentacion_id)
        )
        return {key: int(value) for key, value in self.db.execute(statement)}

    def movements(self):
        statement = (
            select(MovimientoStock, ItemStock)
            .join(ItemStock, (ItemStock.local_id == MovimientoStock.local_id) & (ItemStock.id == MovimientoStock.item_stock_id))
            .where(MovimientoStock.local_id == self.local_id)
            .order_by(MovimientoStock.creado_en.desc(), MovimientoStock.id.desc())
        )
        return self.db.execute(statement).all()

    def calculations(self, event_id):
        statement = self.scoped(CalculoEvento).where(CalculoEvento.evento_id == event_id).order_by(
            CalculoEvento.version.desc()
        )
        return list(self.db.scalars(statement))

    def calculation(self, event_id, version, *, lock=False):
        statement = self.scoped(CalculoEvento).where(
            CalculoEvento.evento_id == event_id, CalculoEvento.version == version
        )
        return self.db.scalar(statement.with_for_update() if lock else statement)

    def needs(self, calculation_id, *, lock=False):
        statement = self.scoped(NecesidadBebida).where(NecesidadBebida.calculo_id == calculation_id).order_by(
            NecesidadBebida.bebida_id
        )
        return list(self.db.scalars(statement.with_for_update() if lock else statement))
