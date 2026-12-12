from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from .auth import AuthError

BASE_UNITS = {"conservador": 3, "normal": 4, "generoso": 5}


@dataclass(frozen=True)
class Portion:
    beverage_id: int
    percentage: Decimal
    service_ml: int
    container_ml: int


@dataclass(frozen=True)
class Estimate:
    units: int
    milliliters: int
    containers: int


@dataclass(frozen=True)
class Calculation:
    units: int
    duration_factor: Fraction
    estimates: dict[int, Estimate]


class ServicioCalculo(ABC):
    @abstractmethod
    def calculate(self, adults: int, minutes: int, consumption: str, portions: list[Portion]) -> Calculation:
        raise NotImplementedError


class CalculoClasico(ServicioCalculo):
    def calculate(self, adults: int, minutes: int, consumption: str, portions: list[Portion]) -> Calculation:
        if (
            not portions or any(not 0 <= portion.percentage <= 100 for portion in portions)
            or sum(portion.percentage for portion in portions) != Decimal("100")
        ):
            raise AuthError(400, "La distribución debe sumar exactamente 100 %.")
        ids = {portion.beverage_id for portion in portions}
        if len(ids) != len(portions):
            raise AuthError(400, "Elegí una sola presentación por bebida.")
        duration = min(Fraction(3, 2), max(Fraction(1, 2), Fraction(minutes, 240)))
        exact_units = adults * BASE_UNITS[consumption] * duration
        whole, rest = divmod(exact_units.numerator, exact_units.denominator)
        units = whole + int(2 * rest >= exact_units.denominator)
        quotas = {
            portion.beverage_id: Fraction(units) * Fraction(portion.percentage) / 100 for portion in portions
        }
        allocated = {key: quota.numerator // quota.denominator for key, quota in quotas.items()}
        by_remainder = sorted(ids, key=lambda key: (-(quotas[key] - allocated[key]), key))
        for key in by_remainder[:units - sum(allocated.values())]:
            allocated[key] += 1
        results = {}
        for portion in portions:
            count = allocated[portion.beverage_id]
            milliliters = count * portion.service_ml
            containers = (milliliters + portion.container_ml - 1) // portion.container_ml
            results[portion.beverage_id] = Estimate(count, milliliters, containers)
        return Calculation(units, duration, results)
