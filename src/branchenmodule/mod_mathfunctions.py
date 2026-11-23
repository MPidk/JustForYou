"""Branchenmodul Mathematische Funktionen (/F400/–/F440/), alle Verfahren selbst umgesetzt."""

from collections.abc import Sequence
from decimal import Decimal

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculationError,
    FunctionResult,
    ParameterDef,
    ResultItem,
    ValidationError,
    format_number,
    is_representable,
    round_significant,
)
from grundrechner.mod_fractions import fraction_text

MAX_FACTORIAL = 170
MAX_PRIME_LIMIT = 1_000_000
HERON_TOLERANCE = Decimal("1E-25")
TOO_LARGE = "Das Ergebnis ist zu groß und kann nicht dargestellt werden."

ZAHL_N = ParameterDef("n", minimum=0, maximum=MAX_FACTORIAL, integer=True)
RADIKAND = ParameterDef("Radikand x", minimum=0)
BASIS = ParameterDef("Basis")
EXPONENT = ParameterDef("Exponent")
UNTERGRENZE = ParameterDef("Untergrenze", minimum=0, maximum=MAX_PRIME_LIMIT, integer=True)
OBERGRENZE = ParameterDef("Obergrenze", minimum=0, maximum=MAX_PRIME_LIMIT, integer=True)
DEZIMALZAHL = ParameterDef("Dezimalzahl")


def factorial(number: int) -> int:
    """n! als Produkt 1 · 2 · … · n, 0! = 1."""
    result = 1
    for factor in range(2, number + 1):
        result *= factor
    return result


def square_root(value: Decimal) -> Decimal:
    """Quadratwurzel nach dem Heron-Verfahren."""
    if value < 0:
        raise ValidationError("Die Quadratwurzel einer negativen Zahl ist nicht definiert.")
    if value == 0:
        return Decimal(0)

    approximation = value if value >= 1 else Decimal(1)
    for _ in range(2000):
        next_value = (approximation + value / approximation) / 2
        if abs(next_value - approximation) <= HERON_TOLERANCE * next_value:
            return next_value
        approximation = next_value
    return approximation


def power_value(base: Decimal, exponent: Decimal) -> Decimal:
    """Potenz mit Prüfung des Definitionsbereichs."""
    _check_power((base, exponent))
    if exponent == 0:
        return Decimal(1)
    whole = exponent == exponent.to_integral_value()
    try:
        result = base ** (int(exponent) if whole else exponent)
    except ArithmeticError as error:
        raise CalculationError(TOO_LARGE) from error
    if not is_representable(result):
        raise CalculationError(TOO_LARGE)
    return result


def primes_between(lower: int, upper: int) -> list[int]:
    """Primzahlen von ``lower`` bis ``upper`` mit dem Sieb des Eratosthenes."""
    if upper < 2:
        return []
    sieve = bytearray([1]) * (upper + 1)
    sieve[0] = sieve[1] = 0
    candidate = 2
    while candidate * candidate <= upper:
        if sieve[candidate]:
            multiples = range(candidate * candidate, upper + 1, candidate)
            sieve[multiples.start:multiples.stop:multiples.step] = bytes(len(multiples))
        candidate += 1
    return [number for number in range(max(lower, 2), upper + 1) if sieve[number]]


def _check_power(values: Sequence[Decimal]) -> None:
    if len(values) < 2:
        return
    base, exponent = values[0], values[1]
    if base == 0 and exponent < 0:
        raise ValidationError("0 kann nicht mit einem negativen Exponenten potenziert werden.")
    if base < 0 and exponent != exponent.to_integral_value():
        raise ValidationError(
            "Eine negative Basis ist nur mit ganzzahligem Exponenten definiert."
        )


def _check_primes(values: Sequence[Decimal]) -> None:
    if len(values) >= 2 and values[0] > values[1]:
        raise ValidationError("Die Untergrenze darf nicht über der Obergrenze liegen.")


def _single(task: str, result: Decimal) -> FunctionResult:
    text = format_number(result)
    return FunctionResult(task, text, result, items=(ResultItem("Ergebnis", text, result),))


def _fakultaet(values: Sequence[Decimal]) -> FunctionResult:
    number = int(values[0])
    return _single(f"Fakultät: {number}!", round_significant(factorial(number)))


def _quadratwurzel(values: Sequence[Decimal]) -> FunctionResult:
    result = round_significant(square_root(values[0]))
    return _single(f"Quadratwurzel: √{format_number(values[0])}", result)


def _potenz(values: Sequence[Decimal]) -> FunctionResult:
    base, exponent = values
    result = round_significant(power_value(base, exponent))
    return _single(f"Potenz: {format_number(base)} hoch {format_number(exponent)}", result)


def _primzahlen(values: Sequence[Decimal]) -> FunctionResult:
    lower, upper = int(values[0]), int(values[1])
    found = primes_between(lower, upper)
    text = ", ".join(map(str, found)) if found else "keine Primzahl"
    return FunctionResult(
        f"Primzahlen von {lower} bis {upper}",
        text,
        Decimal(len(found)),
        items=(
            ResultItem("Anzahl", str(len(found)), Decimal(len(found))),
            ResultItem("Primzahlen", text, None),
        ),
    )


def _dezimal_zu_bruch(values: Sequence[Decimal]) -> FunctionResult:
    value = values[0]
    text = fraction_text(float(value))
    simple, _separator, mixed = text.partition(" = ")
    items = [ResultItem("Bruch", simple, value)]
    if mixed:
        items.append(ResultItem("Gemischter Bruch", mixed, value))
    return FunctionResult(
        f"Dezimalzahl in Bruch: {format_number(value)}", text, value, items=tuple(items)
    )


FUNCTIONS = (
    BranchFunction(
        key="fakultaet",
        title="Fakultät",
        description="n! = 1 · 2 · … · n",
        help_text=(
            "Die Fakultät n! ist das Produkt aller natürlichen Zahlen von 1 bis n. "
            "Gerechnet wird schrittweise: Startwert 1, dann nacheinander mit 2, 3 und so "
            "weiter bis n multiplizieren. Nach Definition ist 0! = 1. "
            f"Darstellbar sind Werte bis {MAX_FACTORIAL}!, das Ergebnis wird auf sechs "
            "signifikante Stellen gerundet."
        ),
        parameters=(ZAHL_N,),
        compute=_fakultaet,
    ),
    BranchFunction(
        key="quadratwurzel",
        title="Quadratwurzel",
        description="√x nach dem Heron-Verfahren",
        help_text=(
            "Die Quadratwurzel wird mit dem Heron-Verfahren angenähert. "
            "Ausgehend von einem Startwert wird immer wieder der Mittelwert aus dem "
            "Näherungswert und x geteilt durch den Näherungswert gebildet, bis sich der "
            "Wert nicht mehr ändert. Die Wurzel ist nur für x ≥ 0 definiert."
        ),
        parameters=(RADIKAND,),
        compute=_quadratwurzel,
    ),
    BranchFunction(
        key="potenz",
        title="Potenz",
        description="Basis hoch Exponent",
        help_text=(
            "Berechnet Basis hoch Exponent, also bei ganzzahligem Exponenten die Basis so "
            "oft mit sich selbst multipliziert, wie der Exponent angibt. Ein negativer "
            "Exponent bedeutet 1 geteilt durch die Potenz mit positivem Exponenten, "
            "z. B. 2 hoch −2 = 1/4 = 0,25. 0 hoch einer negativen Zahl ist nicht definiert, "
            "eine negative Basis nur mit ganzzahligem Exponenten."
        ),
        parameters=(BASIS, EXPONENT),
        compute=_potenz,
        check=_check_power,
    ),
    BranchFunction(
        key="primzahlen",
        title="Primzahlen",
        description="Alle Primzahlen zwischen Unter- und Obergrenze",
        help_text=(
            "Die Primzahlen werden mit dem Sieb des Eratosthenes bestimmt. "
            "Alle Zahlen bis zur Obergrenze gelten zunächst als Primzahlkandidaten; für jede "
            "noch nicht gestrichene Zahl ab 2 werden ihre Vielfachen gestrichen. Übrig "
            "bleiben die Primzahlen, angezeigt ab der Untergrenze. "
            "Die Obergrenze darf höchstens 1.000.000 betragen."
        ),
        parameters=(UNTERGRENZE, OBERGRENZE),
        compute=_primzahlen,
        check=_check_primes,
    ),
    BranchFunction(
        key="dezimal_zu_bruch",
        title="Dezimalzahl in Bruch",
        description="Gekürzter gemeiner Bruch, gekürzt mit dem ggT nach Euklid",
        help_text=(
            "Die Dezimalzahl wird ohne Komma als Zähler geschrieben, der Nenner ist 10 hoch "
            "Anzahl der Nachkommastellen (0,125 = 125/1000). Danach wird mit dem größten "
            "gemeinsamen Teiler gekürzt, den der euklidische Algorithmus liefert: Die "
            "größere Zahl wird so lange durch den Rest der Division ersetzt, bis der Rest 0 "
            "ist. Werte über 1 werden zusätzlich als gemischter Bruch angezeigt."
        ),
        parameters=(DEZIMALZAHL,),
        compute=_dezimal_zu_bruch,
    ),
)


class MathModule(BranchModule):
    """Fakultät, Quadratwurzel, Potenz, Primzahlen und Dezimalzahl in Bruch."""

    key = "mod_mathfunctions"
    title = "Mathematische Funktionen"

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        return FUNCTIONS


def branch_module() -> BranchModule:
    return MathModule()
