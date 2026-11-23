from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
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


def format_plain(value: float) -> str:
    """Zahl ohne Exponentschreibweise mit Dezimalkomma, z. B. für Ans in Ausdrücken."""
    text = format(Decimal(repr(float(value))).normalize(), "f")
    return text.replace("-", "−").replace(".", ",")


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


DECIMAL_DIGITS = "0123456789"


@dataclass(frozen=True)
class ParameterDef:
    """
    Beschreibt einen Parameter, den das Eingabemodul abfragt (/F100/-/F140/).

    Bei ``choices`` wählt der Benutzer einen Eintrag per Schaltfläche, der
    zurückgegebene Wert ist dann der Index des Eintrags.
    """

    name: str
    unit: str = ""
    minimum: float | None = None
    maximum: float | None = None
    minimum_exclusive: bool = False
    integer: bool = False
    digits: str = DECIMAL_DIGITS
    choices: tuple[str, ...] = ()

    @property
    def allows_negative(self) -> bool:
        return not self.choices and (self.minimum is None or self.minimum < 0)

    @property
    def allows_decimal(self) -> bool:
        return not self.choices and not self.integer

    def range_text(self) -> str:
        """Lesbarer Definitionsbereich für Fehlermeldungen und Hilfetexte."""
        if self.choices:
            return "eine der angebotenen Auswahlmöglichkeiten"
        kind = "ganze Zahl" if self.integer else "Zahl"
        low = None if self.minimum is None else format_number(self.minimum)
        high = None if self.maximum is None else format_number(self.maximum)
        unit = f" {self.unit}" if self.unit else ""
        if low is not None and high is not None:
            if self.minimum_exclusive:
                return f"{kind} größer als {low} und höchstens {high}{unit}"
            return f"{kind} von {low} bis {high}{unit}"
        if low is not None:
            if self.minimum_exclusive:
                return f"{kind} größer als {low}{unit}"
            return f"{kind} ab {low}{unit}"
        if high is not None:
            return f"{kind} bis {high}{unit}"
        return kind

    def check(self, value: float) -> None:
        """Prüft den Wert gegen den Definitionsbereich (/F130/)."""
        if value != value or value in (float("inf"), float("-inf")):
            raise ValidationError(f"{self.name}: Bitte eine gültige Zahl eingeben.")
        if self.choices:
            if value != int(value) or not 0 <= value < len(self.choices):
                raise ValidationError(f"{self.name}: Bitte eine Auswahl treffen.")
            return
        problem = (
            (self.integer and value != int(value))
            or (self.minimum is not None and value < self.minimum)
            or (self.minimum is not None and self.minimum_exclusive and value == self.minimum)
            or (self.maximum is not None and value > self.maximum)
        )
        if problem:
            message = f"{self.name}: Erlaubt ist eine {self.range_text()}"
            raise ValidationError(message if message.endswith(".") else message + ".")
        if self.digits != DECIMAL_DIGITS:
            text = format_number(abs(value)).replace(",", "")
            if any(digit not in self.digits for digit in text):
                raise ValidationError(
                    f"{self.name}: Erlaubt sind nur die Ziffern {', '.join(self.digits)}."
                )


@dataclass(frozen=True)
class ResultItem:
    """
    Ein beschrifteter Einzelwert eines Ergebnisses, z. B. ("Binär", "1010₂", 10).

    ``value`` ist der Zahlenwert, den der Benutzer in eine andere Eingabe
    übernehmen kann; None, wenn der Eintrag keinen sinnvollen Zahlenwert hat.
    ``entries`` sind bei langen Listen (z. B. allen Primzahlen bis 1.000.000)
    die einzelnen Listeneinträge; die Oberfläche zeigt sie seitenweise, statt
    ``text`` zu kürzen. Gespeichert wird ``entries`` nicht.
    """

    label: str
    text: str
    value: float | None = None
    entries: tuple[str, ...] = ()


@dataclass(frozen=True)
class FunctionResult:
    """
    Ergebnis einer Branchenfunktion für die Ergebnisliste.

    ``task`` ist der Aufgabentext, ``result`` der formatierte Ergebnistext,
    ``value`` der wichtigste Zahlenwert (für Ans und Nebenrechnungen),
    ``extra`` optionale Zusatzdaten für die Oberfläche (z. B. Kursverlauf),
    ``items`` alle Einzelwerte mit Beschriftung für die übersichtliche Anzeige
    und das Übernehmen aus der Ergebnisliste. Ist ``items`` leer, gilt das
    Ergebnis als ein einziger Wert ``value``.
    """

    task: str
    result: str
    value: float
    extra: object = None
    items: tuple[ResultItem, ...] = ()


@dataclass(frozen=True)
class BranchFunction:
    """
    Eine Funktion eines Branchenmoduls (z. B. „% dazu“).

    Das Eingabemodul fragt die Parameter nacheinander ab. Mit ``repeat_last``
    wird der letzte Parameter wiederholt, bis der Benutzer „Fertig“ wählt.
    ``adjust`` passt einen Parameter abhängig von bisherigen Werten an,
    ``check`` prüft die bisher eingegebenen Werte gemeinsam und wirft
    ``ValidationError``. ``background`` kennzeichnet Funktionen mit
    Netzwerkzugriff, die nicht im GUI-Thread laufen dürfen. Mit
    ``list_input`` darf der wiederholte letzte Parameter auch als Liste
    eingegeben werden (z. B. „1, 2, 2, 3“); das setzt ``repeat_last`` und
    einen ganzzahligen Parameter voraus, damit das Komma eindeutig trennt.
    """

    key: str
    title: str
    description: str
    help_text: str
    parameters: tuple[ParameterDef, ...]
    compute: Callable[[Sequence[float]], FunctionResult]
    repeat_last: bool = False
    adjust: Callable[[int, Sequence[float], ParameterDef], ParameterDef] | None = None
    check: Callable[[Sequence[float]], None] | None = None
    background: bool = False
    list_input: bool = False

    def parameter(self, index: int, values: Sequence[float]) -> ParameterDef:
        """Parameter Nummer ``index`` (ab 0) nach den bisherigen ``values``."""
        if index >= len(self.parameters) and not self.repeat_last:
            raise IndexError(index)
        base = self.parameters[min(index, len(self.parameters) - 1)]
        if self.adjust is None:
            return base
        return self.adjust(index, values, base)

    def is_complete(self, count: int) -> bool:
        """True, wenn mit ``count`` Werten gerechnet werden kann."""
        return count >= len(self.parameters)

    def run(self, values: Sequence[float]) -> FunctionResult:
        """Prüft alle Werte erneut und rechnet."""
        if not self.is_complete(len(values)):
            raise ValidationError("Es fehlen noch Eingaben.")
        for index, value in enumerate(values):
            self.parameter(index, values[:index]).check(value)
        if self.check is not None:
            self.check(values)
        return self.compute(values)


class BranchModule(ABC):
    """
    Schnittstelle, die jedes Branchenmodul implementiert (Kap. 9.2).

    Jede Moduldatei ``src/branchenmodule/mod_*.py`` stellt eine Funktion
    ``branch_module() -> BranchModule`` bereit.
    """

    key: str = ""
    title: str = ""
    modes: tuple[str, ...] = ()

    @abstractmethod
    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls; ``mode`` ist einer der ``modes`` oder None."""
        raise NotImplementedError

    def function(self, key: str, mode: str | None = None) -> BranchFunction:
        for function in self.functions(mode):
            if function.key == key:
                return function
        raise KeyError(key)

