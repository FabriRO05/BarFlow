from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from ..models import Bebida, MovimientoStock, Presentacion, Ubicacion
from .auth import AuthError, utc_now
from .operational_inputs import MAX_STOCK, decimal, ident, integer, iso, require, words

BASE_DRINKS = (
    {"nombre": "Agua", "marca": "", "categoria": "Agua", "grado_alcoholico": None, "servicio_ml": None},
    {"nombre": "Cerveza", "marca": "", "categoria": "Cerveza", "grado_alcoholico": None, "servicio_ml": None},
    {"nombre": "Gaseosa", "marca": "", "categoria": "Gaseosa", "grado_alcoholico": None, "servicio_ml": None},
    {"nombre": "Vino", "marca": "", "categoria": "Vino", "grado_alcoholico": None, "servicio_ml": None},
)
BASE_FORMATS = {"Agua": ("Botella", 500), "Cerveza": ("Lata", 473), "Gaseosa": ("Botella", 1500), "Vino": ("Botella", 750)}
DRINK_FIELDS = ("nombre", "marca", "categoria", "grado_alcoholico", "servicio_ml")


def drink_data(row):
    data = {name: getattr(row, name) for name in DRINK_FIELDS}
    if data["grado_alcoholico"] is not None:
        data["grado_alcoholico"] = str(data["grado_alcoholico"])
    return {"id": str(row.id), **data}


def presentation_data(row, owner):
    data = {"id": str(row.id), "bebida_id": str(row.bebida_id), "envase": row.envase, "volumen_ml": row.volumen_ml}
    if owner:
        data["costo"] = str(row.costo) if row.costo is not None else None
    return data


def catalog(repo, owner):
    return {
        "bebidas": [drink_data(row) for row in repo.list(Bebida)],
        "presentaciones": [presentation_data(row, owner) for row in repo.list(Presentacion)],
    }


def import_catalog(repo):
    repo.lock_local()
    repo.seed_base(list(BASE_DRINKS), [])
    base_drinks, _ = repo.base_catalog()
    base_formats = [
        {"bebida_base_id": row.id, "envase": BASE_FORMATS[row.nombre][0], "volumen_ml": BASE_FORMATS[row.nombre][1]}
        for row in base_drinks
        if row.marca == "" and row.nombre in BASE_FORMATS and row.categoria == row.nombre
    ]
    repo.seed_base([], base_formats)
    base_drinks, base_formats = repo.base_catalog()
    local_drinks, local_formats = repo.copied_catalog()
    copied = {row.bebida_base_id: row for row in local_drinks if row.bebida_base_id is not None}
    copied_formats = {row.presentacion_base_id for row in local_formats}
    formats = {(row.bebida_id, row.envase, row.volumen_ml) for row in local_formats}
    now = utc_now()
    counts = {"bebidas": 0, "presentaciones": 0}
    for base in base_drinks:
        if base.id not in copied:
            data = {field: getattr(base, field) for field in DRINK_FIELDS}
            copied[base.id] = repo.add(Bebida(local_id=repo.local_id, bebida_base_id=base.id, creado_en=now, **data))
            counts["bebidas"] += 1
    for base in base_formats:
        drink_id = copied[base.bebida_base_id].id
        if base.id in copied_formats or (drink_id, base.envase, base.volumen_ml) in formats:
            continue
        repo.add(Presentacion(
            local_id=repo.local_id, bebida_id=drink_id, presentacion_base_id=base.id,
            envase=base.envase, volumen_ml=base.volumen_ml, creado_en=now,
        ))
        counts["presentaciones"] += 1
    return counts


def editable(repo, model, row_id):
    if row_id is None:
        return model(local_id=repo.local_id, creado_en=utc_now())
    return require(repo, model, row_id, lock=True)


def save(repo, row, data):
    for field, value in data.items():
        setattr(row, field, value)
    try:
        return repo.add(row)
    except IntegrityError as error:
        if getattr(error.orig, "args", ())[:1] == (1062,):
            raise AuthError(409, "Ya existe un registro con esos datos en el local.") from None
        raise


def save_drink(repo, data, row_id=None):
    portion = data.get("servicio_ml")
    values = {
        "nombre": words(data.get("nombre"), "nombre", 100),
        "marca": words(data.get("marca", ""), "marca", 100, optional=True),
        "categoria": words(data.get("categoria"), "categoría", 80),
        "grado_alcoholico": decimal(data.get("grado_alcoholico"), "grado alcohólico", Decimal("100"), optional=True),
        "servicio_ml": integer(portion, "volumen de servicio", 1) if portion is not None else None,
    }
    repo.lock_local()
    return drink_data(save(repo, editable(repo, Bebida, row_id), values))


def save_presentation(repo, data, row_id=None):
    values = {
        "envase": words(data.get("envase"), "envase", 80),
        "volumen_ml": integer(data.get("volumen_ml"), "volumen", 1),
        "costo": decimal(data.get("costo"), "costo", Decimal("999999999999.99"), optional=True),
    }
    repo.lock_local()
    row = editable(repo, Presentacion, row_id)
    if row_id is None:
        drink_id = ident(data.get("bebida_id"), "bebida")
        require(repo, Bebida, drink_id)
        values["bebida_id"] = drink_id
    elif row.volumen_ml != values["volumen_ml"] and repo.presentation_in_use(row.id, row.bebida_id):
        raise AuthError(409, "La presentación ya tiene uso operativo. Creá una nueva para cambiar el volumen.")
    return presentation_data(save(repo, row, values), True)


def location_data(row):
    return {"id": str(row.id), "nombre": row.nombre}


def save_location(repo, data, row_id=None):
    values = {"nombre": words(data.get("nombre"), "ubicación", 100)}
    return location_data(save(repo, editable(repo, Ubicacion, row_id), values))


def stock_data(row):
    return {
        "id": str(row.id), "presentacion_id": str(row.presentacion_id), "ubicacion_id": str(row.ubicacion_id),
        "cantidad": row.cantidad, "minimo": row.minimo, "alerta": row.cantidad < row.minimo,
    }


def movement_data(row, item):
    return {
        "id": str(row.id), "presentacion_id": str(item.presentacion_id), "ubicacion_id": str(item.ubicacion_id),
        "usuario_id": str(row.usuario_id), "tipo": row.tipo, "cantidad": abs(row.delta), "delta": row.delta,
        "anterior": row.cantidad_anterior, "resultante": row.cantidad_resultante,
        "motivo": row.motivo, "creado_en": iso(row.creado_en),
    }


def stock_for_write(repo, data):
    presentation_id = ident(data.get("presentacion_id"), "presentación")
    location_id = ident(data.get("ubicacion_id"), "ubicación")
    # Serializa también la creación de una combinación que todavía carece de fila.
    repo.lock_local()
    require(repo, Presentacion, presentation_id)
    require(repo, Ubicacion, location_id)
    return repo.stock_item(presentation_id, location_id)


def minimum(repo, data):
    value = integer(data.get("minimo"), "mínimo", 0)
    item = stock_for_write(repo, data)
    item.minimo = value
    return stock_data(item)


def move(repo, user_id, data):
    kind = data.get("tipo")
    if kind not in ("entrada", "salida", "ajuste"):
        raise AuthError(400, "Seleccioná un tipo de movimiento.")
    count = integer(data.get("cantidad"), "cantidad", -MAX_STOCK if kind == "ajuste" else 1)
    if not count:
        raise AuthError(400, "El ajuste debe cambiar la cantidad.")
    delta = -count if kind == "salida" else count
    reason = words(data.get("motivo"), "motivo", 255)
    item = stock_for_write(repo, data)
    movement = record_movement(repo, item, user_id, kind, delta, reason)
    return {"movimiento": movement_data(movement, item), "existencia": stock_data(item)}


def record_movement(repo, item, user_id, kind, delta, reason):
    result = item.cantidad + delta
    if not 0 <= result <= MAX_STOCK:
        raise AuthError(409, "El movimiento supera el stock disponible o el límite de cantidad.")
    movement = MovimientoStock(
        local_id=repo.local_id, item_stock_id=item.id, usuario_id=user_id, tipo=kind, delta=delta,
        cantidad_anterior=item.cantidad, cantidad_resultante=result, motivo=reason, creado_en=utc_now(),
    )
    item.cantidad = result
    return repo.add(movement)
