import hashlib
import math
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import timedelta

from ..models import FeedbackIA, ItemSugerenciaIA, SugerenciaIA
from .ai_contract import (
    CONTRACT_VERSION, MAX_ITEMS, AllowedPortion, InvalidRecommendation, ValidatedRecommendation, exact_keys, validate,
)
from .auth import AuthError, utc_now
from .gemini import ProviderFailure
from .operational_inputs import MAX_STOCK, ident, integer, iso, require


LEASE = timedelta(seconds=20)
QUOTA_WINDOW = timedelta(minutes=10)
QUOTA_COUNT = 3
EVENT_TYPES = {"boda", "casamiento", "cumpleanos", "corporativo", "cena", "reunion", "fiesta"}
BEVERAGE_TYPES = {"agua", "cerveza", "vino", "espumante", "destilado", "gaseosa", "jugo", "sin alcohol"}


@dataclass(frozen=True)
class RecommendationJob:
    suggestion_id: int
    context: dict
    allowed: dict[str, AllowedPortion]


def calculation_for(repo, event_id, version):
    calculation = repo.calculation(event_id, version)
    if calculation is None:
        raise AuthError(404, "El cálculo no está disponible en este local.")
    return calculation


def effective_amount(need):
    return need.ajustada if need.ajustada is not None else need.estimada


def controlled_category(text, allowed):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    key = " ".join("".join(char for char in normalized if not unicodedata.combining(char)).split())
    return key if key in allowed else "otro"


def context_for(repo, calculation, suggestion_id):
    params = calculation.parametros
    needs = repo.needs(calculation.id)
    if not 1 <= len(needs) <= MAX_ITEMS:
        raise InvalidRecommendation("La versión no tiene una distribución compatible.")
    categories = repo.categories([need.bebida_id for need in needs])
    allowed = {}
    rows = []
    for need in needs:
        base = effective_amount(need)
        if not 0 <= base <= MAX_STOCK:
            raise InvalidRecommendation("La cantidad clásica supera el límite operativo.")
        beverage = "b" + secrets.token_hex(8)
        presentation = "p" + secrets.token_hex(8)
        allowed[beverage] = AllowedPortion(need.bebida_id, presentation, base)
        rows.append({
            "bebida_ref": beverage, "presentacion_ref": presentation,
            "categoria": controlled_category(categories.get(need.bebida_id, ""), BEVERAGE_TYPES),
            "volumen_envase_ml": need.volumen_envase_ml, "servicio_ml": need.servicio_ml,
            "cantidad_base": base, "cantidad_maxima": min(MAX_STOCK, base + (base + 1) // 2),
        })
    context = {
        "calculo_version": calculation.version, "adultos": params["adultos"],
        "duracion_minutos": params["duracion_minutos"], "consumo_previsto": params["consumo"],
        "tipo_evento": controlled_category(params["tipo_evento"], EVENT_TYPES),
        "presentaciones": rows, "historial_consumo": None,
    }
    return RecommendationJob(suggestion_id, context, allowed)


def mark_fallback(row, reason, now):
    row.estado = "fallback"
    row.motivo_fallback = reason
    row.finalizado_en = now


def admit(repo, calculation, actor, key, model):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
        raise AuthError(400, "Enviá una clave de idempotencia válida.")
    digest = hashlib.sha256(f"recomendar:{calculation.id}".encode("ascii")).hexdigest()
    repo.lock_local()
    now = utc_now()
    existing = repo.by_key(actor, key)
    if existing is not None:
        if existing.huella_solicitud != digest:
            raise AuthError(409, "La clave de idempotencia ya se usó para otro cálculo.")
        if existing.estado == "pendiente" and existing.vence_en <= now:
            mark_fallback(existing, "intento_vencido", now)
        return existing, None, False

    pending = repo.pending()
    if pending is not None:
        if pending.vence_en > now:
            raise AuthError(409, "Ya hay una generación en curso para este local.")
        mark_fallback(pending, "intento_vencido", now)

    recent = repo.recent_attempts(actor, now - QUOTA_WINDOW, QUOTA_COUNT)
    if len(recent) >= QUOTA_COUNT:
        retry_after = max(1, math.ceil((recent[-1] + QUOTA_WINDOW - now).total_seconds()))
        raise AuthError(429, "Alcanzaste el límite de recomendaciones de este local.", retry_after=retry_after)
    row = repo.add(SugerenciaIA(
        local_id=repo.local_id, calculo_id=calculation.id, solicitante_id=actor,
        version=repo.next_version(calculation.id), contrato_version=CONTRACT_VERSION, modelo=model,
        estado="pendiente", clave_idempotencia=key, huella_solicitud=digest, creado_en=now, vence_en=now + LEASE,
    ))
    try:
        job = context_for(repo, calculation, row.id)
    except InvalidRecommendation:
        mark_fallback(row, "contexto_fuera_de_limites", now)
        job = None
    return row, job, True


def run_provider(provider, job):
    try:
        raw = provider.recommend(job.context)
        return validate(raw, job.context["calculo_version"], job.allowed)
    except InvalidRecommendation:
        return "respuesta_invalida"
    except ProviderFailure as error:
        return error.reason
    except TimeoutError:
        return "timeout"
    except ConnectionError:
        return "error_red"


def suggestion_for(repo, calculation, suggestion_id, *, lock=False):
    row = require(repo, SugerenciaIA, suggestion_id, lock=lock)
    if row.calculo_id != calculation.id:
        raise AuthError(404, "La recomendación no pertenece a esta versión.")
    return row


def finish(repo, calculation, suggestion_id, outcome):
    repo.lock_local()
    row = suggestion_for(repo, calculation, suggestion_id, lock=True)
    if row.estado != "pendiente":
        return row
    now = utc_now()
    if row.vence_en <= now:
        mark_fallback(row, "intento_vencido", now)
    elif isinstance(outcome, ValidatedRecommendation):
        for beverage_id, (count, reason) in outcome.items.items():
            repo.add(ItemSugerenciaIA(
                local_id=repo.local_id, calculo_id=calculation.id, sugerencia_id=row.id, bebida_id=beverage_id,
                cantidad_envases=count, justificacion=reason,
            ))
        row.estado = "lista"
        row.finalizado_en = now
        row.advertencias = outcome.warnings
    else:
        mark_fallback(row, outcome, now)
    return row


def summary(row, now):
    expired = row.estado == "pendiente" and row.vence_en <= now
    status = "fallback" if expired else row.estado
    return {
        "id": str(row.id), "version": row.version, "estado": status,
        "origen": {"lista": "gemini", "fallback": "clasico"}.get(status),
        "modelo": row.modelo, "creado_en": iso(row.creado_en),
        "motivo_fallback": "intento_vencido" if expired else row.motivo_fallback,
    }


def history(repo, calculation, before, limit):
    rows = repo.history(calculation.id, before, limit + 1)
    now = utc_now()
    return {
        "sugerencias": [summary(row, now) for row in rows[:limit]],
        "siguiente": str(rows[limit - 1].id) if len(rows) > limit else None,
    }


def feedback_data(row):
    return {
        "id": str(row.id), "accion": row.accion, "ajustes": row.ajustes or [],
        "usuario_id": str(row.usuario_id), "creado_en": iso(row.creado_en),
    }


def detail(repo, calculation, row, *, lock=False):
    result = summary(row, utc_now())
    base = []
    items = []
    stored = repo.items(row.id, lock=lock) if row.estado == "lista" else []
    recommendations = {item.bebida_id: item for item in stored}
    for need in repo.needs(calculation.id):
        effective = effective_amount(need)
        info = {
            "bebida_id": str(need.bebida_id), "presentacion_id": str(need.presentacion_id),
            "bebida_nombre": need.bebida_nombre, "bebida_marca": need.bebida_marca,
            "envase": need.envase, "volumen_envase_ml": need.volumen_envase_ml,
            "estimada": str(need.estimada), "ajustada": None if need.ajustada is None else str(need.ajustada),
            "cantidad_base": str(effective),
        }
        base.append(info)
        recommendation = recommendations.get(need.bebida_id)
        if recommendation is not None:
            items.append({
                "bebida_id": info["bebida_id"], "presentacion_id": info["presentacion_id"],
                "cantidad_envases": recommendation.cantidad_envases, "justificacion": recommendation.justificacion,
                "diferencia": str(recommendation.cantidad_envases - effective),
            })
    return result | {
        "calculo_version": calculation.version, "historial_consumo_disponible": False, "base": base,
        "recomendaciones": items, "advertencias": row.advertencias or [],
        "feedback": [feedback_data(record) for record in repo.feedback(row.id, lock=lock)] if row.estado == "lista" else [],
    }


def record_feedback(repo, calculation, suggestion_id, actor, data):
    action = data.get("accion")
    keys = ("accion", "ajustes") if action == "ajustar" else ("accion",)
    if action not in ("aceptar", "rechazar", "ajustar") or not exact_keys(data, keys):
        raise AuthError(400, "Enviá una decisión de feedback válida.")
    row = suggestion_for(repo, calculation, suggestion_id, lock=True)
    if row.estado != "lista":
        raise AuthError(409, "Solo se puede responder a una recomendación de Gemini disponible.")
    changes = None
    if action == "ajustar":
        available = {item.bebida_id for item in repo.items(row.id, lock=True)}
        entries = data["ajustes"]
        if not isinstance(entries, list) or not 1 <= len(entries) <= len(available):
            raise AuthError(400, "Ingresá al menos un ajuste válido.")
        changes = []
        for entry in entries:
            if not exact_keys(entry, ("bebida_id", "cantidad_envases")):
                raise AuthError(400, "Ingresá un ajuste válido.")
            beverage = ident(entry["bebida_id"], "bebida")
            if beverage not in available:
                raise AuthError(400, "La bebida es ajena a la recomendación o está repetida.")
            available.remove(beverage)
            count = integer(entry["cantidad_envases"], "cantidad", 0, MAX_STOCK)
            changes.append({"bebida_id": str(beverage), "cantidad_envases": count})
    return repo.add(FeedbackIA(
        local_id=repo.local_id, sugerencia_id=row.id, usuario_id=actor, accion=action, ajustes=changes, creado_en=utc_now(),
    ))
