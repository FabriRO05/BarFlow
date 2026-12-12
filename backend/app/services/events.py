from decimal import Decimal

from ..models import Bebida, CalculoEvento, Evento, NecesidadBebida, Presentacion
from . import calculation
from .auth import AuthError, utc_now
from .operational_inputs import ID_LIMIT, MAX_STOCK, decimal, ident, integer, iso, require, utc_date, words

CLASSIC = calculation.CalculoClasico()
MAX_PORTIONS = 60
COCKTAIL_MODE_ENABLED = False
NEED_FIELDS = (
    "bebida_id", "presentacion_id", "porcentaje", "unidades", "servicio_ml", "volumen_total_ml", "volumen_envase_ml",
    "estimada", "ajustada", "bebida_nombre", "bebida_marca", "envase", "modo_servicio",
)


def event_data(row):
    return {
        "id": str(row.id), "nombre": row.nombre, "fecha": iso(row.fecha), "tipo": row.tipo, "adultos": row.adultos,
        "duracion_minutos": row.duracion_minutos, "consumo": row.consumo, "estado": row.estado,
        "version_vigente": row.ultima_version or None,
    }


def save_event(repo, data, row_id=None):
    consumption = data.get("consumo")
    if not isinstance(consumption, str) or consumption not in calculation.BASE_UNITS:
        raise AuthError(400, "Seleccioná una modalidad de consumo.")
    values = {
        "nombre": words(data.get("nombre"), "nombre", 150),
        "tipo": words(data.get("tipo"), "tipo", 80),
        "fecha": utc_date(data.get("fecha")),
        "adultos": integer(data.get("adultos"), "adultos", 1, MAX_STOCK // 8),
        "duracion_minutos": integer(data.get("duracion_minutos"), "duración", 1),
        "consumo": consumption,
    }
    if row_id is None:
        event = Evento(local_id=repo.local_id, creado_en=utc_now(), estado="borrador", ultima_version=0, **values)
    else:
        event = require(repo, Evento, row_id, lock=True)
        if event.estado not in ("borrador", "calculado"):
            raise AuthError(409, "El evento no se puede editar en su estado actual.")
        for field, value in values.items():
            setattr(event, field, value)
    return event_data(repo.add(event))


def version_summary(row):
    return {
        "version": row.version, "tipo": row.tipo, "parametros": row.parametros,
        "unidades_totales": row.unidades_totales, "creado_en": iso(row.creado_en),
    }


def version_data(repo, row, needs):
    totals = repo.stock_totals([need.presentacion_id for need in needs])
    items = []
    for need in needs:
        available = totals.get(need.presentacion_id, 0)
        effective = need.ajustada if need.ajustada is not None else need.estimada
        values = {field: getattr(need, field) for field in NEED_FIELDS}
        for field in ("bebida_id", "presentacion_id", "porcentaje", "volumen_total_ml", "estimada", "ajustada"):
            if values[field] is not None:
                values[field] = str(values[field])
        items.append({**values, "stock": str(available), "faltante": str(max(0, effective - available))})
    return {**version_summary(row), "necesidades": items}


def get_version(repo, event_id, number):
    row = repo.calculation(event_id, number)
    if row is None:
        raise AuthError(404, "La versión no está disponible en este local.")
    return version_data(repo, row, repo.needs(row.id))


def add_version(repo, event, kind, params, total, rows):
    version = repo.add(CalculoEvento(
        local_id=repo.local_id, evento_id=event.id, version=event.ultima_version + 1, tipo=kind,
        parametros=params, unidades_totales=total, creado_en=utc_now(),
    ))
    needs = [
        repo.add(NecesidadBebida(local_id=repo.local_id, calculo_id=version.id, **row))
        for row in sorted(rows, key=lambda item: item["bebida_id"])
    ]
    event.estado = "calculado"
    event.ultima_version = version.version
    return version_data(repo, version, needs)


def prepare_portion(repo, data):
    if not isinstance(data, dict):
        raise AuthError(400, "La distribución debe contener presentaciones válidas.")
    mode = data.get("modo_servicio", "porcion")
    if mode == "trago" and not COCKTAIL_MODE_ENABLED:
        raise AuthError(400, "El modo trago está deshabilitado. Usá el modo porción.")
    if mode not in ("porcion", "trago"):
        raise AuthError(400, "Seleccioná un modo de servicio.")
    selected = require(repo, Presentacion, ident(data.get("presentacion_id"), "presentación"), lock=True)
    drink = require(repo, Bebida, selected.bebida_id)
    percent = decimal(data.get("porcentaje"), "porcentaje", Decimal("100"))
    if mode == "trago":
        if drink.grado_alcoholico is None or drink.grado_alcoholico <= 0:
            raise AuthError(400, "Configurá el grado alcohólico para usar esta bebida como ingrediente de un trago.")
        service_ml = integer(data.get("trago_ml", 45), "mililitros del ingrediente", 1)
    else:
        service_ml = drink.servicio_ml
        if service_ml is None:
            raise AuthError(400, f"Configurá el volumen de servicio de {drink.nombre}.")
    portion = calculation.Portion(drink.id, percent, service_ml, selected.volumen_ml)
    snapshot = {
        "bebida_id": drink.id, "presentacion_id": selected.id, "porcentaje": percent,
        "servicio_ml": service_ml, "volumen_envase_ml": selected.volumen_ml, "bebida_nombre": drink.nombre,
        "bebida_marca": drink.marca, "envase": selected.envase, "modo_servicio": mode,
    }
    return portion, snapshot


def confirm(repo, event_id, data, strategy: calculation.ServicioCalculo = CLASSIC):
    distribution = data.get("distribucion")
    if not isinstance(distribution, list) or not 1 <= len(distribution) <= MAX_PORTIONS:
        raise AuthError(400, f"Elegí entre 1 y {MAX_PORTIONS} bebidas para confirmar el cálculo.")
    # Conserva el orden de bloqueo de una edición de volumen y lee la presentación vigente.
    repo.lock_local()
    event = require(repo, Evento, event_id, lock=True)
    portions, snapshots = zip(*(prepare_portion(repo, row) for row in distribution))
    result = strategy.calculate(event.adultos, event.duracion_minutos, event.consumo, list(portions))
    factor = result.duration_factor
    params = {
        "adultos": event.adultos, "duracion_minutos": event.duracion_minutos, "consumo": event.consumo,
        "tipo_evento": event.tipo, "fecha_evento": iso(event.fecha),
        "factor_duracion": str(factor), "unidades_base": calculation.BASE_UNITS[event.consumo],
    }
    rows = []
    for snapshot in snapshots:
        estimate = result.estimates[snapshot["bebida_id"]]
        rows.append({
            **snapshot, "unidades": estimate.units, "volumen_total_ml": estimate.milliliters,
            "estimada": estimate.containers, "ajustada": None,
        })
    return add_version(repo, event, "clasico", params, result.units, rows)


def adjust(repo, event_id, number, data):
    repo.lock_local()
    event = require(repo, Evento, event_id, lock=True)
    if number != event.ultima_version:
        raise AuthError(409, "Actualizá el evento antes de ajustar la versión vigente.")
    source = repo.calculation(event_id, number, lock=True)
    if source is None:
        raise AuthError(404, "La versión no está disponible en este local.")
    needs = repo.needs(source.id, lock=True)
    input_rows = data.get("ajustes")
    if not isinstance(input_rows, list) or not 1 <= len(input_rows) <= len(needs):
        raise AuthError(400, "Ingresá al menos un ajuste válido.")
    allowed = {need.presentacion_id for need in needs}
    updates = {}
    for row in input_rows:
        if not isinstance(row, dict):
            raise AuthError(400, "Ingresá un ajuste válido.")
        key = ident(row.get("presentacion_id"), "presentación")
        if key not in allowed or key in updates or "cantidad" not in row:
            raise AuthError(400, "El ajuste debe corresponder a una presentación de la versión.")
        count = row["cantidad"]
        if isinstance(count, str) and count.isascii() and count.isdecimal() and len(count) <= 20:
            count = int(count)
        updates[key] = None if count is None else integer(count, "cantidad ajustada", 0, ID_LIMIT)

    rows = [{**{field: getattr(need, field) for field in NEED_FIELDS},
             "ajustada": updates.get(need.presentacion_id, need.ajustada)} for need in needs]
    params = {**source.parametros, "version_anterior": source.version}
    return add_version(repo, event, "ajuste", params, source.unidades_totales, rows)
