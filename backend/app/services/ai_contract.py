import json
from dataclasses import dataclass

from .operational_inputs import MAX_STOCK


MAX_ITEMS = 60
CONTRACT_VERSION = 1
MAX_OUTPUT_BYTES = 48 * 1024

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["calculo_version", "recomendaciones", "advertencias"],
    "properties": {
        "calculo_version": {"type": "integer", "minimum": 1},
        "recomendaciones": {
            "type": "array", "minItems": 1, "maxItems": MAX_ITEMS,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["bebida_ref", "presentacion_ref", "cantidad_envases", "justificacion"],
                "properties": {
                    "bebida_ref": {"type": "string"},
                    "presentacion_ref": {"type": "string"},
                    "cantidad_envases": {"type": "integer", "minimum": 0, "maximum": MAX_STOCK},
                    "justificacion": {"type": "string"},
                },
            },
        },
        "advertencias": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
    },
}


class InvalidRecommendation(ValueError):
    pass


@dataclass(frozen=True)
class AllowedPortion:
    beverage_id: int
    presentation_ref: str
    base: int


@dataclass(frozen=True)
class ValidatedRecommendation:
    items: dict[int, tuple[int, str]]
    warnings: list[str]


def exact_keys(value, keys):
    return isinstance(value, dict) and value.keys() == set(keys)


def strict_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InvalidRecommendation("Claves JSON duplicadas.")
    return result


def valid_text(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip()) and value.isprintable()


def validate(raw, version, allowed):
    try:
        if not isinstance(raw, str) or len(raw) > MAX_OUTPUT_BYTES or len(raw.encode("utf-8")) > MAX_OUTPUT_BYTES:
            raise InvalidRecommendation("Tamaño de respuesta fuera del límite.")
        data = json.loads(raw, object_pairs_hook=strict_object)
    except (ValueError, RecursionError):
        raise InvalidRecommendation("Respuesta JSON inválida.") from None
    if not exact_keys(data, RESPONSE_SCHEMA["required"]):
        raise InvalidRecommendation("Estructura de respuesta inválida.")
    if type(data["calculo_version"]) is not int or data["calculo_version"] != version:
        raise InvalidRecommendation("La versión no coincide.")
    rows, warnings = data["recomendaciones"], data["advertencias"]
    if not isinstance(warnings, list) or len(warnings) > 4 or not all(valid_text(w, 160) for w in warnings):
        raise InvalidRecommendation("Advertencias inválidas.")
    if not isinstance(rows, list) or len(rows) != len(allowed) or not 1 <= len(rows) <= MAX_ITEMS:
        raise InvalidRecommendation("Cobertura de bebidas inválida.")
    items = {}
    for row in rows:
        if not exact_keys(row, RESPONSE_SCHEMA["properties"]["recomendaciones"]["items"]["required"]):
            raise InvalidRecommendation("Estructura de recomendación inválida.")
        beverage, presentation = row["bebida_ref"], row["presentacion_ref"]
        if not valid_text(beverage, 20) or not valid_text(presentation, 20):
            raise InvalidRecommendation("Referencias inválidas.")
        portion = allowed.get(beverage)
        if portion is None or presentation != portion.presentation_ref or portion.beverage_id in items:
            raise InvalidRecommendation("Bebida o presentación fuera de la versión, o duplicada.")
        count = row["cantidad_envases"]
        maximum = min(MAX_STOCK, portion.base + (portion.base + 1) // 2)
        if type(count) is not int or not 0 <= count <= maximum:
            raise InvalidRecommendation("Cantidad recomendada fuera de rango.")
        reason = row["justificacion"]
        if not valid_text(reason, 240):
            raise InvalidRecommendation("Justificación inválida.")
        items[portion.beverage_id] = (count, reason)
    return ValidatedRecommendation(items, warnings)
