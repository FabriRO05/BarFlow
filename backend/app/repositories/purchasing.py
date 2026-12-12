from sqlalchemy import or_, select

from ..models import Bebida, CalculoEvento, ItemListaCompra, ItemRecepcion, ItemStock, ListaCompra, Presentacion, RecepcionCompra
from .operations import OperationsRepository


class PurchasingRepository(OperationsRepository):
    def read_rows(self, statement, *, lock=False):
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return list(self.db.scalars(statement))

    def lists_for_role(self, owner):
        statement = self.scoped(ListaCompra)
        if not owner:
            purchased = select(ItemListaCompra.id).where(
                ItemListaCompra.local_id == ListaCompra.local_id,
                ItemListaCompra.lista_id == ListaCompra.id,
                ItemListaCompra.comprado_en.is_not(None),
            ).exists()
            statement = statement.where(or_(ListaCompra.estado == "cerrada",
                                            (ListaCompra.estado == "activa") & purchased))
        return self.read_rows(statement.order_by(ListaCompra.creado_en.desc(), ListaCompra.id.desc()))

    def calculation_source(self, calculation_id, *, lock=False):
        return self.find(CalculoEvento, calculation_id, lock=lock)

    def items(self, list_id, *, lock=False):
        statement = self.scoped(ItemListaCompra).where(ItemListaCompra.lista_id == list_id)
        return self.read_rows(statement.order_by(ItemListaCompra.id), lock=lock)

    def receipts(self, list_id):
        statement = self.scoped(RecepcionCompra).where(RecepcionCompra.lista_id == list_id)
        return self.read_rows(statement.order_by(RecepcionCompra.confirmado_en.desc(), RecepcionCompra.id.desc()))

    def receipt_items(self, list_id, *, lock=False):
        statement = self.scoped(ItemRecepcion).where(ItemRecepcion.lista_id == list_id)
        return self.read_rows(statement.order_by(ItemRecepcion.id), lock=lock)

    def by_key(self, model, key, *, list_id=None):
        statement = self.scoped(model).where(model.clave_idempotencia == key)
        if list_id is not None:
            statement = statement.where(model.lista_id == list_id)
        return next(iter(self.read_rows(statement, lock=True)), None)

    def catalog_snapshots(self, ids):
        if not ids:
            return {}
        statement = (
            self.scoped(Presentacion).add_columns(Bebida)
            .join(Bebida, (Bebida.local_id == Presentacion.local_id) & (Bebida.id == Presentacion.bebida_id))
            .where(Presentacion.id.in_(ids)).order_by(Presentacion.id)
            .with_for_update().execution_options(populate_existing=True)
        )
        return {presentation.id: (presentation, beverage) for presentation, beverage in self.db.execute(statement)}

    def observed_stock(self, ids=None):
        statement = self.scoped(ItemStock)
        if ids is not None:
            if not ids:
                return []
            statement = statement.where(ItemStock.presentacion_id.in_(ids))
        return self.read_rows(statement.order_by(ItemStock.presentacion_id, ItemStock.ubicacion_id), lock=True)
