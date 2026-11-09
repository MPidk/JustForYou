from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

SIGNIFICANT_DIGITS = 6


def round_significant(value: float, digits: int = SIGNIFICANT_DIGITS) -> float:
    if value == 0:
        return 0.0
    number = Decimal(str(value))
    exponent = number.adjusted() - digits + 1
    return float(number.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP))


def round_cents(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def format_number(value: float) -> str:
    if value == 0:
        return "0"
    number = Decimal(str(abs(value))).normalize()
    sign = "-" if value < 0 else ""
    exponent = number.adjusted()
    if exponent >= 15 or exponent <= -10:
        digits = "".join(str(digit) for digit in number.as_tuple().digits)
        mantissa = digits[0] + ("," + digits[1:] if len(digits) > 1 else "")
        return f"{sign}{mantissa}E{exponent:+d}"
    return sign + format(number, "f").replace(".", ",")


def format_cents(value: float) -> str:
    rounded = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(rounded, "f").replace(".", ",")


def format_euro(value: float) -> str:
    return f"{format_cents(value)} €"


class CalculatorError(Exception):
    """Basisklasse für alle Fehler innerhalb der Rechnermodule."""


class ValidationError(CalculatorError):
    """Eingabewert ist ungültig."""


class CalculationError(CalculatorError):
    """Berechnung kann nicht durchgeführt werden."""


@dataclass
class CalculationResult:
    """
    Einheitliches Ergebnis aller Rechnermodule.
    """

    value: float
    expression: str
    unit: str | None = None
    description: str = ""
    detail: str = ""

    def as_parameter(self) -> float:
        """
        Ermöglicht die direkte Verwendung des Ergebnisses
        als Parameter in einem anderen Modul.
        """
        return self.value


class CalculatorModule(ABC):
    """
    Einheitliche Basisklasse für alle Fachmodule.
    """

    name: str = "Unbekanntes Modul"

    @abstractmethod
    def calculate(self, *args, **kwargs) -> CalculationResult:
        """
        Führt die jeweilige Berechnung durch.
        """
        raise NotImplementedError

