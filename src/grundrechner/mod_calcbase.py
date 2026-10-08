from __future__ import annotations

from dataclasses import dataclass
from abc import ABC, abstractmethod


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

