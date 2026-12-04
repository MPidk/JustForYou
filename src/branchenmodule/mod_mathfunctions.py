"""
Branchenmodul Mathematische Funktionen (/F400/–/F430/), alle Verfahren selbst umgesetzt.

„Dezimalzahl in Bruch“ (/F440/) entfällt auf Kundenwunsch: Der Grundrechner
wandelt mit „a/b ⇄ ,“ schon jedes Ergebnis in einen Bruch um.
"""

from collections.abc import Sequence
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext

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

MAX_FACTORIAL = 170
MAX_PRIME_LIMIT = 1_000_000
HERON_TOLERANCE = Decimal("1E-25")
MAX_HERON_STEPS = 2000
WORK_DIGITS = 40
SERIES_EPSILON = Decimal(10) ** -(WORK_DIGITS + 2)
NEAR_ONE = Decimal("0.1")
SMALL_POWER = Decimal("0.5")
TOO_LARGE = "Das Ergebnis ist zu groß und kann nicht dargestellt werden."

ZAHL_N = ParameterDef("n", minimum=0, maximum=MAX_FACTORIAL, integer=True)
RADIKAND = ParameterDef("Radikand x", minimum=0)
BASIS = ParameterDef("Basis")
EXPONENT = ParameterDef("Exponent")
UNTERGRENZE = ParameterDef("Untergrenze", minimum=0, maximum=MAX_PRIME_LIMIT)
OBERGRENZE = ParameterDef("Obergrenze", minimum=0, maximum=MAX_PRIME_LIMIT)


def factorial(number: int) -> int:
    """Fakultät n! als Produkt 1 · 2 · … · n, 0! = 1."""
    result = 1
    for factor in range(2, number + 1):
        result *= factor
    return result


def square_root(value: Decimal) -> Decimal:
    """
    Quadratwurzel nach dem Heron-Verfahren.

    Jeder Schritt nimmt den Mittelwert aus Näherung und ``value / Näherung``.
    Schluss ist, wenn sich die Näherung relativ kaum noch ändert.
    """
    if value < 0:
        raise ValidationError("Die Quadratwurzel einer negativen Zahl ist nicht definiert.")
    if value == 0:
        return Decimal(0)

    approximation = value if value >= 1 else Decimal(1)
    for _ in range(MAX_HERON_STEPS):
        next_value = (approximation + value / approximation) / 2
        change = abs(next_value - approximation)
        if change <= HERON_TOLERANCE * next_value:
            return next_value
        approximation = next_value
    return approximation


def integer_power(base: Decimal, exponent: int) -> Decimal:
    """
    Potenz mit ganzzahligem Exponenten durch schnelles Potenzieren.

    Der Exponent wird binär gelesen: Ist das letzte Bit 1, kommt der aktuelle
    Faktor ins Ergebnis; danach wird der Faktor quadriert und das Bit entfernt.
    Beispiel: x^5 = x^4 · x^1, weil 5 binär 101 ist.
    """
    if exponent < 0:
        return 1 / integer_power(base, -exponent)
    result = Decimal(1)
    factor = base
    while exponent > 0:
        if exponent % 2 == 1:
            result *= factor
        exponent //= 2
        if exponent > 0:
            factor *= factor
    return result


def natural_log(value: Decimal) -> Decimal:
    """
    Natürlicher Logarithmus einer positiven Zahl.

    Der Wert wird mit der Heron-Wurzel so oft halbiert (im Exponenten), bis er
    nahe 1 liegt; dort konvergiert ln(x) = 2·(z + z³/3 + z⁵/5 + …) mit
    z = (x − 1)/(x + 1) schnell. Jede Wurzel verdoppelt das Ergebnis wieder.
    """
    with localcontext() as context:
        context.prec = WORK_DIGITS
        near_one, halvings = _root_until_near_one(value)
        log_near_one = _log_series(near_one)
        return log_near_one * integer_power(Decimal(2), halvings)


def _root_until_near_one(value: Decimal) -> tuple[Decimal, int]:
    """Wurzel ziehen, bis der Wert nahe 1 liegt; liefert Wert und Anzahl der Wurzeln."""
    number = +value
    halvings = 0
    while abs(number - 1) > NEAR_ONE:
        number = square_root(number)
        halvings += 1
    return number, halvings


def _log_series(number: Decimal) -> Decimal:
    """ln(x) für x nahe 1 über die Reihe 2·(z + z³/3 + z⁵/5 + …) mit z = (x − 1)/(x + 1)."""
    ratio = (number - 1) / (number + 1)
    ratio_squared = ratio * ratio
    term = ratio
    total = ratio
    denominator = 1
    while abs(term) > SERIES_EPSILON:
        term *= ratio_squared
        denominator += 2
        total += term / denominator
    return 2 * total


def exponential(power: Decimal) -> Decimal:
    """
    Exponentialfunktion: e hoch ``power`` über die Taylor-Reihe 1 + y + y²/2! + ….

    Große Exponenten werden zuerst halbiert, bis die Reihe schnell konvergiert;
    das Ergebnis wird danach entsprechend oft quadriert, denn e^y = (e^(y/2))².
    """
    with localcontext() as context:
        context.prec = WORK_DIGITS
        reduced, halvings = _halve_until_small(power)
        total = _taylor_series(reduced)
        for _ in range(halvings):
            total *= total
        return total


def _halve_until_small(power: Decimal) -> tuple[Decimal, int]:
    """``power`` halbieren, bis der Betrag höchstens 0,5 ist; liefert Wert und Anzahl."""
    reduced = +power
    halvings = 0
    while abs(reduced) > SMALL_POWER:
        reduced /= 2
        halvings += 1
    return reduced, halvings


def _taylor_series(power: Decimal) -> Decimal:
    """e^y = 1 + y + y²/2! + y³/3! + …, jeder Summand aus dem vorigen: · y / n."""
    term = Decimal(1)
    total = Decimal(1)
    count = 0
    while abs(term) > SERIES_EPSILON:
        count += 1
        term = term * power / count
        total += term
    return total


def power_value(base: Decimal, exponent: Decimal) -> Decimal:
    """
    Bereich prüfen; ganzzahlig per integer_power, sonst exp(Exponent · ln Basis); zu groß: Fehler.

    Ganzzahlige Exponenten über ``integer_power``; gebrochene Exponenten bei
    positiver Basis über Basis^Exponent = e^(Exponent · ln Basis).
    """
    _check_power((base, exponent))
    if exponent == 0:
        return Decimal(1)
    try:
        result = _power(base, exponent)
    except ArithmeticError as error:
        raise CalculationError(TOO_LARGE) from error
    if not is_representable(result):
        raise CalculationError(TOO_LARGE)
    return result


def _power(base: Decimal, exponent: Decimal) -> Decimal:
    """Basis^Exponent je nach Fall: ganzer Exponent, Basis 0 oder über e und ln."""
    if _is_whole(exponent):
        return integer_power(base, int(exponent))
    if base == 0:
        return Decimal(0)
    return exponential(exponent * natural_log(base))


def _is_whole(value: Decimal) -> bool:
    """True, wenn ``value`` keine Nachkommastellen hat."""
    return value == value.to_integral_value()


def primes_between(lower: int, upper: int) -> list[int]:
    """
    Primzahlen von ``lower`` bis ``upper`` mit dem Sieb des Eratosthenes.

    1. ``sieve`` hat für jede Zahl von 0 bis ``upper`` ein Byte: 1 heißt „noch
       Primzahlkandidat“, 0 heißt „gestrichen“. Am Anfang ist alles 1, nur 0 und
       1 werden sofort gestrichen, weil sie keine Primzahlen sind.
    2. ``candidate`` läuft ab 2 aufwärts. Ist die Zahl noch nicht gestrichen,
       ist sie eine Primzahl, und alle ihre Vielfachen werden gestrichen.
    3. Gestrichen wird erst ab ``candidate * candidate``: Kleinere Vielfache wie
       2 · 7 sind schon beim kleineren Faktor (hier 2) gestrichen worden.
    4. Aus demselben Grund endet die Schleife, sobald ``candidate * candidate``
       über ``upper`` liegt: Jede zusammengesetzte Zahl bis ``upper`` hat einen
       Teiler, der höchstens so groß wie ihre Wurzel ist, und ist damit schon
       gestrichen.
    5. Das Streichen geschieht in einem Schritt: Der Ausschnitt
       ``sieve[start:stop:schritt]`` trifft genau die Vielfachen und wird mit
       Nullbytes überschrieben. Das ist viel schneller als eine eigene Schleife.
    6. Übrig bleiben die Zahlen mit 1; zurückgegeben werden davon die ab
       ``lower`` (mindestens 2).

    Beispiel bis 30: Mit 2 fallen 4, 6, 8 … 30 weg, mit 3 fallen 9, 15, 21, 27
    weg, mit 5 fällt 25 weg. Bei 6 ist 6 · 6 = 36 > 30, also Schluss. Übrig:
    2, 3, 5, 7, 11, 13, 17, 19, 23, 29. Bis 1.000.000 dauert das deutlich unter
    einer Sekunde (/L30/).
    """
    if upper < 2:
        return []
    sieve = bytearray([1]) * (upper + 1)
    sieve[0] = 0
    sieve[1] = 0
    candidate = 2
    while candidate * candidate <= upper:
        if sieve[candidate] == 1:
            _strike_multiples(sieve, candidate)
        candidate += 1
    start = max(lower, 2)
    return [number for number in range(start, upper + 1) if sieve[number]]


def _strike_multiples(sieve: bytearray, prime: int) -> None:
    """Alle Vielfachen von ``prime`` ab ``prime²`` in einem Schritt auf 0 setzen."""
    first = prime * prime
    end = len(sieve)
    count = len(range(first, end, prime))
    sieve[first:end:prime] = bytes(count)


def whole_limits(lower: Decimal, upper: Decimal) -> tuple[int, int]:
    """
    Grenzen mit Komma auf die ganzen Zahlen dazwischen bringen.

    Die Untergrenze wird aufgerundet, die Obergrenze abgerundet, z. B. 2,5 bis
    10,7 → 3 bis 10. Primzahlen sind ganze Zahlen; so liegt jede gefundene
    Primzahl wirklich zwischen den eingegebenen Grenzen.
    """
    return (
        int(lower.to_integral_value(rounding=ROUND_CEILING)),
        int(upper.to_integral_value(rounding=ROUND_FLOOR)),
    )


def _check_power(values: Sequence[Decimal]) -> None:
    """Potenz vorab prüfen: 0 hoch negativ und negative Basis hoch Bruch ablehnen."""
    if len(values) < 2:
        return
    base = values[0]
    exponent = values[1]
    if base == 0 and exponent < 0:
        raise ValidationError("0 kann nicht mit einem negativen Exponenten potenziert werden.")
    if base < 0 and not _is_whole(exponent):
        raise ValidationError(
            "Eine negative Basis ist nur mit ganzzahligem Exponenten definiert."
        )


def _check_primes(values: Sequence[Decimal]) -> None:
    """Prüfen, dass die Untergrenze nicht über der Obergrenze liegt."""
    if len(values) >= 2 and values[0] > values[1]:
        raise ValidationError("Die Untergrenze darf nicht über der Obergrenze liegen.")


def _single(task: str, result: Decimal) -> FunctionResult:
    """Ergebnis mit genau einer Ergebniszeile."""
    text = format_number(result)
    return FunctionResult(task, text, result, items=(ResultItem("Ergebnis", text, result),))


def _fakultaet(values: Sequence[Decimal]) -> FunctionResult:
    """Fakultät der Zahl berechnen."""
    number = int(values[0])
    return _single(f"Fakultät: {number}!", round_significant(factorial(number)))


def _quadratwurzel(values: Sequence[Decimal]) -> FunctionResult:
    """Quadratwurzel der Zahl berechnen."""
    result = round_significant(square_root(values[0]))
    return _single(f"Quadratwurzel: √{format_number(values[0])}", result)


def _potenz(values: Sequence[Decimal]) -> FunctionResult:
    """Basis hoch Exponent berechnen."""
    base, exponent = values
    result = round_significant(power_value(base, exponent))
    return _single(f"Potenz: {format_number(base)} hoch {format_number(exponent)}", result)


def _primzahlen(values: Sequence[Decimal]) -> FunctionResult:
    """Alle Primzahlen zwischen Unter- und Obergrenze suchen."""
    found = primes_between(*whole_limits(values[0], values[1]))
    entries = tuple(map(str, found))
    text = ", ".join(entries) if found else "keine Primzahl"
    return FunctionResult(
        f"Primzahlen von {format_number(values[0])} bis {format_number(values[1])}",
        text,
        Decimal(len(found)),
        items=(
            ResultItem("Anzahl", str(len(found)), Decimal(len(found))),
            ResultItem("Primzahlen", text, None, entries),
        ),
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
        example=((5,), 120),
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
        example=((2,), Decimal("1.41421")),
    ),
    BranchFunction(
        key="potenz",
        title="Potenz",
        description="Basis hoch Exponent",
        help_text=(
            "Berechnet Basis hoch Exponent, also bei ganzzahligem Exponenten die Basis so "
            "oft mit sich selbst multipliziert, wie der Exponent angibt. Ein negativer "
            "Exponent bedeutet 1 geteilt durch die Potenz mit positivem Exponenten, "
            "z. B. 2 hoch −2 = 1/4 = 0,25. Ein gebrochener Exponent wird über Logarithmus "
            "und Exponentialfunktion berechnet: Basis hoch Exponent = e hoch (Exponent mal "
            "ln Basis), beide als Reihe, z. B. 2 hoch 0,5 = 1,41421. 0 hoch einer negativen "
            "Zahl ist nicht definiert, eine negative Basis nur mit ganzzahligem Exponenten."
        ),
        parameters=(BASIS, EXPONENT),
        compute=_potenz,
        example=((2, -2), Decimal("0.25")),
        check=_check_power,
    ),
    BranchFunction(
        key="primzahlen",
        title="Primzahlen",
        description="Alle Primzahlen zwischen Unter- und Obergrenze",
        help_text=(
            "Die Primzahlen werden mit dem Sieb des Eratosthenes bestimmt. "
            "Alle Zahlen bis zur Obergrenze gelten zunächst als Primzahlkandidaten. "
            "Ab 2 wird jede Zahl, die noch nicht gestrichen ist, als Primzahl erkannt, und "
            "alle ihre Vielfachen werden gestrichen, beginnend bei ihrem Quadrat. Sobald "
            "das Quadrat größer als die Obergrenze ist, ist das Sieb fertig. Übrig bleiben "
            "die Primzahlen, angezeigt ab der Untergrenze. Beispiel bis 30: Mit 2, 3 und 5 "
            "wird gestrichen, übrig bleiben 2, 3, 5, 7, 11, 13, 17, 19, 23 und 29. "
            "Die Grenzen dürfen Kommazahlen sein; gesucht wird zwischen ihnen "
            "(2,5 bis 10,7 heißt 3 bis 10). Die Obergrenze darf höchstens 1.000.000 "
            "betragen. Lange Listen zeigt die Ergebnistabelle seitenweise."
        ),
        parameters=(UNTERGRENZE, OBERGRENZE),
        compute=_primzahlen,
        example=((10, 30), 6),
        check=_check_primes,
    ),
)


class MathModule(BranchModule):
    """Fakultät, Quadratwurzel, Potenz und Primzahlen."""

    key = "mod_mathfunctions"
    title = "Mathematische Funktionen"
    history_name = "Mathe-Rechner"
    order = 30

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        return FUNCTIONS


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``MathModule``."""
    return MathModule()
