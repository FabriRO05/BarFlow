from sqlalchemy import select

from ..models import Bebida, FeedbackIA, ItemSugerenciaIA, SugerenciaIA
from .operations import OperationsRepository


class AiRepository(OperationsRepository):
    def pending(self):
        statement = self.scoped(SugerenciaIA).where(SugerenciaIA.estado == "pendiente")
        return self.db.scalar(statement.with_for_update().execution_options(populate_existing=True))

    def by_key(self, actor, key):
        statement = self.scoped(SugerenciaIA).where(
            SugerenciaIA.solicitante_id == actor, SugerenciaIA.clave_idempotencia == key,
        )
        return self.db.scalar(statement.with_for_update().execution_options(populate_existing=True))

    def recent_attempts(self, actor, since, limit):
        statement = select(SugerenciaIA.creado_en).where(
            SugerenciaIA.local_id == self.local_id, SugerenciaIA.solicitante_id == actor,
            SugerenciaIA.creado_en > since,
        ).order_by(SugerenciaIA.creado_en.desc(), SugerenciaIA.id.desc()).limit(limit)
        return list(self.db.scalars(statement.with_for_update()))

    def next_version(self, calculation_id):
        statement = select(SugerenciaIA.version).where(
            SugerenciaIA.local_id == self.local_id, SugerenciaIA.calculo_id == calculation_id,
        ).order_by(SugerenciaIA.version.desc()).limit(1)
        return (self.db.scalar(statement.with_for_update()) or 0) + 1

    def categories(self, beverage_ids):
        statement = select(Bebida.id, Bebida.categoria).where(
            Bebida.local_id == self.local_id, Bebida.id.in_(beverage_ids),
        )
        return dict(self.db.execute(statement).all())

    def history(self, calculation_id, before, limit):
        statement = self.scoped(SugerenciaIA).where(SugerenciaIA.calculo_id == calculation_id)
        if before is not None:
            statement = statement.where(SugerenciaIA.id < before)
        return list(self.db.scalars(statement.order_by(SugerenciaIA.id.desc()).limit(limit)))

    def items(self, suggestion_id, *, lock=False):
        statement = self.scoped(ItemSugerenciaIA).where(ItemSugerenciaIA.sugerencia_id == suggestion_id)
        if lock:
            statement = statement.with_for_update()
        return list(self.db.scalars(statement.order_by(ItemSugerenciaIA.bebida_id)))

    def feedback(self, suggestion_id, *, lock=False):
        statement = self.scoped(FeedbackIA).where(FeedbackIA.sugerencia_id == suggestion_id)
        if lock:
            statement = statement.with_for_update()
        return list(self.db.scalars(statement.order_by(FeedbackIA.id)))
