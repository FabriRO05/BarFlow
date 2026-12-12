import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal, localcontext

from ..models import Evento, ItemListaCompra, ItemRecepcion, ListaCompra, RecepcionCompra, Ubicacion
from .auth import AuthError, utc_now
from .inventory import record_movement
from .operational_inputs import ID_LIMIT, MAX_STOCK, decimal, ident, integer, iso, require, words


COST_LIMIT = Decimal("999999999999.99")


def idempotency_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise AuthError(400, "Enviá una clave de idempotencia válida.")
    return value


def fingerprint(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def matching_request(row, digest):
    if row.huella_solicitud != digest:
        raise AuthError(409, "La clave de idempotencia ya se usó para otra solicitud.")


def quantity(value, *, minimum=0, maximum=ID_LIMIT):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        value = int(value)
    return integer(value, "cantidad", minimum, maximum)


def stock_totals(rows):
    totals = Counter()
    for row in rows:
        totals[row.presentacion_id] += row.cantidad
    return totals


def snapshot(presentation, beverage):
    return {
        "bebida_nombre": beverage.nombre, "bebida_marca": beverage.marca,
        "envase": presentation.envase, "volumen_envase_ml": presentation.volumen_ml,
    }


def new_item(repo, purchase, presentation, labels, origin, target, stock, suggested, details):
    if max(target, stock, suggested) > ID_LIMIT:
        raise AuthError(409, "Las cantidades superan el límite de la lista.")
    return repo.add(ItemListaCompra(
        local_id=repo.local_id, lista_id=purchase.id, presentacion_id=presentation.id, origen=origin,
        cantidad_objetivo=target, stock_observado=stock, cantidad_sugerida=suggested,
        cantidad_planificada=suggested, detalle_origen=details,
        costo_unitario_estimado=presentation.costo, **labels,
    ))


def build_event_items(repo, purchase, calculation):
    needs = repo.needs(calculation.id, lock=True)
    catalog = repo.catalog_snapshots([row.presentacion_id for row in needs])
    totals = stock_totals(repo.observed_stock(catalog.keys()))
    for row in needs:
        presentation, _ = catalog[row.presentacion_id]
        target = row.estimada if row.ajustada is None else row.ajustada
        stock = totals[presentation.id]
        labels = {field: getattr(row, field) for field in ("bebida_nombre", "bebida_marca", "envase", "volumen_envase_ml")}
        new_item(repo, purchase, presentation, labels, "evento", target, stock, max(0, target - stock), [{
            "estimada": str(row.estimada), "ajustada": None if row.ajustada is None else str(row.ajustada),
        }])


def build_restock_items(repo, purchase):
    stock = repo.observed_stock()
    totals = stock_totals(stock)
    target = Counter()
    missing = Counter()
    details = defaultdict(list)
    for row in stock:
        difference = max(0, row.minimo - row.cantidad)
        target[row.presentacion_id] += row.minimo
        missing[row.presentacion_id] += difference
        details[row.presentacion_id].append({
            "ubicacion_id": str(row.ubicacion_id), "minimo": row.minimo, "stock": row.cantidad, "faltante": difference,
        })
    catalog = repo.catalog_snapshots([key for key in missing if missing[key] > 0])
    for key, (presentation, beverage) in catalog.items():
        new_item(repo, purchase, presentation, snapshot(presentation, beverage), "minimo",
                 target[key], totals[key], missing[key], details[key])


def create(repo, actor, data, key):
    key = idempotency_key(key)
    kind = data.get("tipo")
    if kind not in ("evento", "reposicion"):
        raise AuthError(400, "Elegí el tipo de lista.")
    title = words(data.get("titulo", ""), "título", 150, optional=True)
    event_id = version = None
    if kind == "evento":
        event_id = ident(data.get("evento_id"), "evento")
        version = integer(data.get("version"), "versión", 1)
    elif data.get("evento_id") is not None or data.get("version") is not None:
        raise AuthError(400, "Una lista de reposición general no tiene evento.")
    digest = fingerprint([kind, title or None, event_id, version])
    repo.lock_local()
    existing = repo.by_key(ListaCompra, key)
    if existing is not None:
        matching_request(existing, digest)
        return existing, False
    calculation = None
    default_title = "Reposición general"
    if kind == "evento":
        event = require(repo, Evento, event_id, lock=True)
        calculation = repo.calculation(event_id, version, lock=True)
        if calculation is None:
            raise AuthError(404, "La versión no está disponible en este local.")
        default_title = event.nombre
    purchase = repo.add(ListaCompra(
        local_id=repo.local_id, calculo_id=calculation.id if calculation is not None else None,
        tipo=kind, titulo=title or default_title, estado="borrador", moneda="ARS",
        creado_por=actor, creado_en=utc_now(), revision=1, clave_idempotencia=key, huella_solicitud=digest,
    ))
    if calculation is None:
        build_restock_items(repo, purchase)
    else:
        build_event_items(repo, purchase, calculation)
    return purchase, True


def get_list(repo, list_id, owner, *, lock=False):
    purchase = require(repo, ListaCompra, list_id, lock=lock)
    items = repo.items(list_id, lock=lock)
    if not owner and (
        purchase.estado not in ("activa", "cerrada") or not any(row.comprado_en is not None for row in items)
    ):
        raise AuthError(404, "La lista no está disponible en este local.")
    return purchase, items


def edit(repo, list_id, data):
    expected_revision = integer(data.get("revision"), "revisión", 1)
    changes = data.get("items", [])
    if not isinstance(changes, list) or not all(isinstance(row, dict) for row in changes):
        raise AuthError(400, "Enviá los ítems a modificar.")
    updates = {}
    for row in changes:
        presentation = ident(row.get("presentacion_id"), "presentación")
        if presentation in updates:
            raise AuthError(400, "La presentación está repetida.")
        updates[presentation] = quantity(row.get("cantidad_planificada"))
    title = words(data["titulo"], "título", 150) if "titulo" in data else None
    if not updates and title is None:
        raise AuthError(400, "Ingresá algún cambio para guardar.")
    repo.lock_local()
    purchase, items = get_list(repo, list_id, True, lock=True)
    if purchase.estado != "borrador" or purchase.revision != expected_revision:
        raise AuthError(409, "Actualizá la lista antes de editar el borrador.")
    by_presentation = {row.presentacion_id: row for row in items}
    new_ids = updates.keys() - by_presentation.keys()
    if new_ids and purchase.tipo != "reposicion":
        raise AuthError(400, "La presentación no pertenece al cálculo.")
    catalog = repo.catalog_snapshots(new_ids)
    if new_ids != catalog.keys():
        raise AuthError(404, "La presentación no está disponible en este local.")
    totals = stock_totals(repo.observed_stock(new_ids))
    for key, (presentation, beverage) in catalog.items():
        by_presentation[key] = new_item(repo, purchase, presentation, snapshot(presentation, beverage), "manual",
                                       0, totals[key], 0, [])
    for key, amount in updates.items():
        by_presentation[key].cantidad_planificada = amount
    if title is not None:
        purchase.titulo = title
    purchase.revision += 1
    return purchase


def activate(repo, list_id, data):
    expected_revision = integer(data.get("revision"), "revisión", 1)
    repo.lock_local()
    purchase, items = get_list(repo, list_id, True, lock=True)
    if purchase.estado != "borrador" or purchase.revision != expected_revision:
        raise AuthError(409, "Actualizá la lista antes de activarla.")
    if not any(row.cantidad_planificada > 0 for row in items):
        raise AuthError(400, "Agregá al menos una cantidad positiva para activar la lista.")
    purchase.estado = "activa"
    purchase.activado_en = utc_now()
    purchase.revision += 1
    return purchase


def cancel(repo, list_id):
    repo.lock_local()
    purchase, items = get_list(repo, list_id, True, lock=True)
    if purchase.estado not in ("borrador", "activa") or any(row.comprado_en is not None for row in items):
        raise AuthError(409, "Solo se puede cancelar una lista sin compras ni recepciones.")
    if repo.receipt_items(list_id, lock=True):
        raise AuthError(409, "La lista ya tiene recepciones.")
    purchase.estado = "cancelada"
    purchase.cancelado_en = utc_now()
    purchase.revision += 1
    return purchase


def mark_purchased(repo, list_id, item_id, actor, data):
    cost = decimal(data.get("costo_unitario_compra"), "costo real unitario", COST_LIMIT, optional=True)
    repo.lock_local()
    purchase, items = get_list(repo, list_id, True, lock=True)
    item = next((row for row in items if row.id == item_id), None)
    if item is None:
        raise AuthError(404, "El ítem no pertenece a esta lista.")
    if item.comprado_en is not None and item.costo_unitario_compra == cost:
        return purchase
    if purchase.estado != "activa" or item.cantidad_planificada <= 0 or item.comprado_en is not None:
        raise AuthError(409, "El ítem no está disponible para marcarlo como comprado.")
    item.comprado_en = utc_now()
    item.comprado_por = actor
    item.costo_unitario_compra = cost
    return purchase


def receipt_input(data):
    lines = data.get("items")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 200:
        raise AuthError(400, "Ingresá entre 1 y 200 líneas de recepción.")
    destinations = {}
    for line in lines:
        if not isinstance(line, dict):
            raise AuthError(400, "Ingresá una línea de recepción válida.")
        pair = (ident(line.get("item_lista_id"), "ítem"), ident(line.get("ubicacion_id"), "ubicación"))
        if pair in destinations:
            raise AuthError(400, "Cada ítem y ubicación debe aparecer una sola vez por recepción.")
        destinations[pair] = quantity(line.get("cantidad"), minimum=1, maximum=MAX_STOCK)
    return sorted((item, location, amount) for (item, location), amount in destinations.items())


def received_totals(receipt_items):
    totals = Counter()
    for row in receipt_items:
        totals[row.item_lista_id] += row.cantidad
    return totals


def receive(repo, list_id, actor, owner, data, key):
    key = idempotency_key(key)
    lines = receipt_input(data)
    digest = fingerprint(lines)
    repo.lock_local()
    purchase, items = get_list(repo, list_id, owner, lock=True)
    existing = repo.by_key(RecepcionCompra, key, list_id=list_id)
    if existing is not None:
        matching_request(existing, digest)
        return existing, repo.receipt_items(list_id, lock=True), False
    if purchase.estado != "activa":
        raise AuthError(409, "La lista no está activa para recibir mercadería.")
    planned = {row.id: row for row in items}
    received = received_totals(repo.receipt_items(list_id, lock=True))
    incoming = Counter()
    locations = {}
    for item_id, location_id, amount in lines:
        item = planned.get(item_id)
        if item is None:
            raise AuthError(404, "El ítem no pertenece a esta lista.")
        if item.comprado_en is None:
            raise AuthError(409, "Solo se pueden recibir ítems comprados.")
        if location_id not in locations:
            locations[location_id] = require(repo, Ubicacion, location_id, lock=True)
        incoming[item_id] += amount
        if incoming[item_id] + received[item_id] > item.cantidad_planificada:
            raise AuthError(409, "La recepción supera la cantidad pendiente del ítem.")
    ordered = sorted(lines, key=lambda row: (planned[row[0]].presentacion_id, row[1]))
    stock = {}
    for item_id, location_id, amount in ordered:
        item = repo.stock_item(planned[item_id].presentacion_id, location_id)
        if item.cantidad + amount > MAX_STOCK:
            raise AuthError(409, "La recepción supera el límite de la existencia.")
        stock[item_id, location_id] = item

    receipt = repo.add(RecepcionCompra(
        local_id=repo.local_id, lista_id=list_id, confirmado_por=actor, confirmado_en=utc_now(),
        clave_idempotencia=key, huella_solicitud=digest,
    ))
    records = []
    for item_id, location_id, amount in ordered:
        movement = record_movement(repo, stock[item_id, location_id], actor, "entrada", amount,
                                   f"Recepción de compra #{receipt.id}")
        records.append(repo.add(ItemRecepcion(
            local_id=repo.local_id, lista_id=list_id, recepcion_id=receipt.id, item_lista_id=item_id,
            ubicacion_id=location_id, ubicacion_nombre=locations[location_id].nombre, cantidad=amount,
            movimiento_stock_id=movement.id,
        )))
    if all(received[row.id] + incoming[row.id] == row.cantidad_planificada for row in items):
        purchase.estado = "cerrada"
    return receipt, records, True


def amount_text(value):
    return None if value is None else format(value, ".2f")


def list_summary(purchase):
    return {
        "id": str(purchase.id), "tipo": purchase.tipo, "titulo": purchase.titulo, "estado": purchase.estado,
        "creado_en": iso(purchase.creado_en),
    }


def detail(repo, purchase, items, owner, *, lock=False):
    result = list_summary(purchase)
    received = received_totals(repo.receipt_items(purchase.id, lock=lock))
    total = Decimal(0)
    missing_prices = 0
    rows = []
    for item in sorted(items, key=lambda row: (-row.cantidad_sugerida, row.presentacion_id)):
        if not owner and item.comprado_en is None:
            continue
        count = received[item.id]
        pending = item.cantidad_planificada - count
        row = {
            "id": str(item.id), "presentacion_id": str(item.presentacion_id),
            "bebida_nombre": item.bebida_nombre, "bebida_marca": item.bebida_marca, "envase": item.envase,
            "volumen_envase_ml": item.volumen_envase_ml, "cantidad_planificada": str(item.cantidad_planificada),
            "comprado_en": iso(item.comprado_en) if item.comprado_en is not None else None,
            "cantidad_recibida": str(count), "cantidad_pendiente": str(pending),
        }
        if owner:
            estimate = item.costo_unitario_estimado
            with localcontext(prec=50):
                subtotal = None if estimate is None else estimate * item.cantidad_planificada
                if subtotal is not None:
                    total += subtotal
            missing_prices += estimate is None and item.cantidad_planificada > 0
            row.update(
                origen=item.origen, cantidad_objetivo=str(item.cantidad_objetivo),
                stock_observado=str(item.stock_observado), cantidad_sugerida=str(item.cantidad_sugerida),
                detalle_origen=item.detalle_origen, costo_unitario_estimado=amount_text(estimate),
                costo_unitario_compra=amount_text(item.costo_unitario_compra), subtotal_estimado=amount_text(subtotal),
            )
        rows.append(row)
    result["items"] = rows
    if owner:
        calculation = repo.calculation_source(purchase.calculo_id, lock=lock) if purchase.calculo_id is not None else None
        result.update(
            revision=purchase.revision, moneda=purchase.moneda, total_estimado_conocido=amount_text(total),
            lineas_sin_precio=missing_prices, evento_id=str(calculation.evento_id) if calculation is not None else None,
            version=calculation.version if calculation is not None else None,
        )
    return result


def receipt_data(receipt, rows):
    return {
        "id": str(receipt.id), "confirmado_por": str(receipt.confirmado_por), "confirmado_en": iso(receipt.confirmado_en),
        "items": [{
            "item_lista_id": str(row.item_lista_id), "ubicacion_id": str(row.ubicacion_id),
            "ubicacion_nombre": row.ubicacion_nombre, "cantidad": row.cantidad,
            "movimiento_stock_id": str(row.movimiento_stock_id),
        } for row in rows if row.recepcion_id == receipt.id],
    }
