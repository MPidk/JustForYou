"""Modulvertrag (Kap. 9.2) und Zahlenhilfen: Decimal, Runden, deutsches Format."""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

SIGNIFICANT_DIGITS = 6
MAX_VALUE = Decimal(repr(sys.float_info.max))
CENT = Decimal("0.01")

type NumberLike = Decimal | float | int


def to_decimal(value: NumberLike) -> Decimal:
    """
    Zahl als ``Decimal`` (/M110/).

    Ein ``float`` wird über seine kürzeste Darstellung umgewandelt (``0.1`` wird
    ``Decimal("0.1")``, nicht die binäre Näherung).
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(repr(value))
    return Decimal(value)


def is_representable(value: Decimal) -> bool:
    """True für endliche Zahlen im Bereich, den auch der Grundrechner darstellt."""
    return value.is_finite() and abs(value) <= MAX_VALUE


def round_significant(value: NumberLike, digits: int = SIGNIFICANT_DIGITS) -> Decimal:
    """Auf ``digits`` signifikante Stellen runden, kaufmännisch (ROUND_HALF_UP)."""
    number = to_decimal(value)
    if number.is_zero():
        return Decimal(0)
    exponent = number.adjusted() - digits + 1
    return number.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_UP)


def round_cents(value: NumberLike) -> Decimal:
    """Auf Cent runden, kaufmännisch (ROUND_HALF_UP)."""
    return to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def format_number(value: NumberLike) -> str:
    """Zahl mit Dezimalkomma, ab 10^15 oder unter 10^-9 in E-Schreibweise."""
    number = to_decimal(value)
    if number.is_zero():
        return "0"
    sign = "-" if number < 0 else ""
    number = abs(number).normalize()
    exponent = number.adjusted()
    too_large = exponent >= 15
    too_small = exponent <= -10
    if too_large or too_small:
        return f"{sign}{_mantissa(number)}E{exponent:+d}"
    plain = format(number, "f")
    return sign + plain.replace(".", ",")


def _mantissa(number: Decimal) -> str:
    """Ziffern einer Zahl als Mantisse mit einer Vorkommastelle, z. B. „1,25“ für 125000."""
    digits = ""
    for digit in number.as_tuple().digits:
        digits += str(digit)
    first, rest = digits[0], digits[1:]
    if rest:
        return f"{first},{rest}"
    return first


def format_plain(value: NumberLike) -> str:
    """Zahl ohne Exponentschreibweise mit Dezimalkomma, z. B. für Ans in Ausdrücken."""
    text = format(to_decimal(value).normalize(), "f")
    return text.replace("-", "−").replace(".", ",")


def format_cents(value: NumberLike) -> str:
    """Betrag auf Cent gerundet mit Dezimalkomma, z. B. „12,50“."""
    return format(round_cents(value), "f").replace(".", ",")


def format_euro(value: NumberLike) -> str:
    """Betrag in Euro, z. B. „12,50 €“."""
    return f"{format_cents(value)} €"


class CalculatorError(Exception):
    """Basisklasse für alle Fehler innerhalb der Rechnermodule."""


class ValidationError(CalculatorError):
    """Eingabewert ist ungültig."""


class CalculationError(CalculatorError):
    """Berechnung kann nicht durchgeführt werden."""


DECIMAL_DIGITS = "0123456789"
CODE_CHARACTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-^="
CODE_MAX_LENGTH = 16
_CODE_BASE = len(CODE_CHARACTERS) + 1
INVALID_CODE = "Der Wert ist kein gültiges Kürzel."


def encode_code(code: str) -> Decimal:
    """
    Kürzel wie „AAPL“ oder „SAP.DE“ als ganze Zahl, damit es als ``Decimal`` durch den Vertrag geht.

    Jedes Zeichen ist eine Ziffer zur Basis 41 (0 kommt nicht vor), so ist die
    Umkehrung ``decode_code`` eindeutig. Höchstens ``CODE_MAX_LENGTH`` Zeichen aus
    ``CODE_CHARACTERS``; das Ergebnis hat dann höchstens 26 Stellen und bleibt exakt.
    """
    length_ok = 0 < len(code) <= CODE_MAX_LENGTH
    characters_ok = all(char in CODE_CHARACTERS for char in code)
    if not (length_ok and characters_ok):
        raise ValidationError(f"„{code}“ ist kein gültiges Kürzel.")
    number = 0
    for char in code:
        digit = CODE_CHARACTERS.index(char) + 1
        number = number * _CODE_BASE + digit
    return Decimal(number)


def decode_code(value: Decimal) -> str:
    """Kürzel zu einem Wert aus ``encode_code``; ValidationError bei jedem anderen Wert."""
    if not is_representable(value) or value <= 0 or not _is_whole(value):
        raise ValidationError(INVALID_CODE)
    number = int(value)
    chars: list[str] = []
    while number > 0:
        number, digit = divmod(number, _CODE_BASE)
        if digit == 0 or len(chars) == CODE_MAX_LENGTH:
            raise ValidationError(INVALID_CODE)
        chars.append(CODE_CHARACTERS[digit - 1])
    chars.reverse()
    return "".join(chars)


def _is_whole(value: Decimal) -> bool:
    """True, wenn ``value`` keine Nachkommastellen hat."""
    return value == value.to_integral_value()


@dataclass(frozen=True)
class SearchHit:
    """
    Ein Treffer einer Suche (z. B. eine Aktie): ``code`` wird gespeichert, ``text`` angezeigt.

    ``code`` muss sich mit ``encode_code`` verschlüsseln lassen.
    """

    code: str
    text: str


type SearchFunction = Callable[[str, float], tuple[SearchHit, ...]]


@dataclass(frozen=True)
class ParameterDef:
    """
    Beschreibt einen Parameter, den das Eingabemodul abfragt (/F100/-/F140/).

    Bei ``choices`` wählt der Benutzer einen Eintrag per Schaltfläche, der
    zurückgegebene Wert ist dann der Index des Eintrags.

    Bei ``search`` gibt es keine feste Liste: Der Benutzer tippt einen Suchtext,
    ``search(text, timeout)`` liefert die Treffer (z. B. über das Internet, die
    Oberfläche ruft sie im Hintergrund auf), und der Wert ist der mit
    ``encode_code`` verschlüsselte ``SearchHit.code`` des gewählten Treffers.
    """

    name: str
    unit: str = ""
    minimum: Decimal | int | None = None
    maximum: Decimal | int | None = None
    minimum_exclusive: bool = False
    integer: bool = False
    digits: str = DECIMAL_DIGITS
    choices: tuple[str, ...] = ()
    search: SearchFunction | None = field(default=None, compare=False)

    @property
    def is_choice(self) -> bool:
        """True, wenn ausgewählt statt eine Zahl getippt wird (feste Liste oder Suche)."""
        return bool(self.choices) or self.search is not None

    @property
    def allows_negative(self) -> bool:
        """True, wenn negative Werte erlaubt sind (Taste ±)."""
        return not self.is_choice and (self.minimum is None or self.minimum < 0)

    @property
    def allows_decimal(self) -> bool:
        """True, wenn Kommazahlen erlaubt sind (Taste ,)."""
        return not self.is_choice and not self.integer

    def range_text(self) -> str:
        """Satz aus minimum/maximum/exklusiv/integer/unit, z. B. „ganze Zahl von 1 bis 10“."""
        if self.search is not None:
            return "ein Treffer der Suche"
        if self.choices:
            return "eine der angebotenen Auswahlmöglichkeiten"
        kind = "ganze Zahl" if self.integer else "Zahl"
        bounds = self._bounds_text()
        if not bounds:
            return kind
        unit = f" {self.unit}" if self.unit else ""
        return f"{kind} {bounds}{unit}"

    def _bounds_text(self) -> str:
        """Grenzen als Text, z. B. „von 1 bis 10“ oder „größer als 0“; leer ohne Grenzen."""
        has_low = self.minimum is not None
        has_high = self.maximum is not None
        low = format_number(self.minimum) if self.minimum is not None else ""
        high = format_number(self.maximum) if self.maximum is not None else ""
        if has_low and has_high:
            if self.minimum_exclusive:
                return f"größer als {low} und höchstens {high}"
            return f"von {low} bis {high}"
        if has_low:
            if self.minimum_exclusive:
                return f"größer als {low}"
            return f"ab {low}"
        if has_high:
            return f"bis {high}"
        return ""

    def check(self, value: Decimal) -> None:
        """ValidationError: keine Zahl, kein Suchcode, falscher Index, außer Bereich, Ziffern."""
        if not is_representable(value):
            raise ValidationError(f"{self.name}: Bitte eine gültige Zahl eingeben.")
        if self.search is not None:
            self._check_search_hit(value)
        elif self.choices:
            self._check_choice(value)
        else:
            self._check_range(value)
            self._check_digits(value)

    def _check_search_hit(self, value: Decimal) -> None:
        """Fehler, wenn ``value`` kein verschlüsseltes Kürzel eines Suchtreffers ist."""
        try:
            decode_code(value)
        except ValidationError as error:
            message = f"{self.name}: Bitte einen Treffer der Suche wählen."
            raise ValidationError(message) from error

    def _check_choice(self, value: Decimal) -> None:
        """Fehler, wenn ``value`` kein gültiger Index in ``choices`` ist."""
        valid_index = _is_whole(value) and 0 <= value < len(self.choices)
        if not valid_index:
            raise ValidationError(f"{self.name}: Bitte eine Auswahl treffen.")

    def _check_range(self, value: Decimal) -> None:
        """Fehler, wenn ``value`` keine ganze Zahl ist (falls verlangt) oder außerhalb liegt."""
        if self._is_in_range(value):
            return
        message = f"{self.name}: Erlaubt ist eine {self.range_text()}"
        if not message.endswith("."):
            message += "."
        raise ValidationError(message)

    def _is_in_range(self, value: Decimal) -> bool:
        """True, wenn ``value`` Ganzzahl-Pflicht, Unter- und Obergrenze einhält."""
        if self.integer and not _is_whole(value):
            return False
        if self.minimum is not None:
            if value < self.minimum:
                return False
            if self.minimum_exclusive and value == self.minimum:
                return False
        return self.maximum is None or value <= self.maximum

    def _check_digits(self, value: Decimal) -> None:
        """Fehler, wenn ``value`` Ziffern außerhalb von ``digits`` enthält (z. B. bei Binär)."""
        if self.digits == DECIMAL_DIGITS:
            return
        text = format_number(abs(value)).replace(",", "")
        for digit in text:
            if digit not in self.digits:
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
    value: Decimal | None = None
    entries: tuple[str, ...] = ()


@dataclass(frozen=True)
class FunctionResult:
    """
    Ergebnis einer Branchenfunktion für die Ergebnisliste.

    ``task`` ist der Aufgabentext, ``result`` der formatierte Ergebnistext,
    ``value`` der wichtigste Zahlenwert (für Ans und Nebenrechnungen),
    ``items`` alle Einzelwerte mit Beschriftung für die übersichtliche Anzeige
    und das Übernehmen aus der Ergebnisliste. Ist ``items`` leer, gilt das
    Ergebnis als ein einziger Wert ``value``. ``series`` ist eine optionale
    Zeitreihe, die die Oberfläche als Verlaufsdiagramm zeigt (z. B. Kursverlauf).
    """

    task: str
    result: str
    value: Decimal
    items: tuple[ResultItem, ...] = ()
    series: Series | None = None


@dataclass(frozen=True)
class Series:
    """
    Zeitreihe für das Verlaufsdiagramm, z. B. Schlusskurse einer Aktie.

    ``title`` steht über dem Diagramm, ``unit`` hinter den Werten (z. B. „€“).
    """

    title: str
    points: tuple[tuple[date, Decimal], ...]
    unit: str = ""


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

    ``example`` ist ein Rechenbeispiel ``(eingaben, erwarteter Wert)``, mit dem
    das Modulregister die Funktion beim Laden prüft (bei einer Auswahl ist die
    Eingabe der Index des Eintrags). ``shows_series`` kennzeichnet Funktionen,
    deren Ergebnis eine Zeitreihe für das Verlaufsdiagramm enthält.
    """

    key: str
    title: str
    description: str
    help_text: str
    parameters: tuple[ParameterDef, ...]
    compute: Callable[[Sequence[Decimal]], FunctionResult]
    repeat_last: bool = False
    adjust: Callable[[int, Sequence[Decimal], ParameterDef], ParameterDef] | None = None
    check: Callable[[Sequence[Decimal]], None] | None = None
    background: bool = False
    list_input: bool = False
    example: tuple[tuple[NumberLike, ...], NumberLike] | None = None
    shows_series: bool = False

    def parameter(self, index: int, values: Sequence[Decimal]) -> ParameterDef:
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

    def run(self, values: Sequence[Decimal]) -> FunctionResult:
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
    ``branch_module() -> BranchModule`` bereit; ``key`` ist der Dateiname ohne
    ``.py``. Ein neues Modul braucht nur diese eine Datei: Das Modulregister
    findet sie selbst und prüft sie mit den ``example``-Beispielen ihrer
    Funktionen. ``history_name`` ist der Name in der Ergebnisliste (ohne
    Angabe der Titel), ``order`` die Position in der Modulleiste, wenn keine
    Kundenauswahl gilt (kleiner steht weiter vorn).
    """

    key: str = ""
    title: str = ""
    history_name: str = ""
    order: int = 100
    modes: tuple[str, ...] = ()

    @property
    def branch_name(self) -> str:
        """Name des Moduls in der Ergebnisliste."""
        return self.history_name or self.title

    def all_functions(self) -> tuple[BranchFunction, ...]:
        """Funktionen aller Modi (ohne Modi: alle Funktionen)."""
        found: list[BranchFunction] = []
        for mode in self.modes or (None,):
            found.extend(self.functions(mode))
        return tuple(found)

    @abstractmethod
    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls; ``mode`` ist einer der ``modes`` oder None."""
        raise NotImplementedError

    def function(self, key: str, mode: str | None = None) -> BranchFunction:
        """Funktion mit Schlüssel ``key``; KeyError, wenn es sie nicht gibt."""
        for function in self.functions(mode):
            if function.key == key:
                return function
        raise KeyError(key)

