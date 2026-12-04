"""
Bruchrechnung für den Grundrechner (Umschalter Bruch/Dezimal, gemischte Brüche).

Liegt bewusst im Grundrechner, damit er ohne das abwählbare Branchenmodul
„Mathematische Funktionen“ auskommt; jenes nutzt diese Funktionen mit.
"""

from decimal import Decimal

from grundrechner.mod_calcbase import (
    CalculationError,
    NumberLike,
    ValidationError,
    round_significant,
    to_decimal,
)


def gcd(first: int, second: int) -> int:
    """Größter gemeinsamer Teiler nach dem euklidischen Algorithmus."""
    first, second = abs(first), abs(second)
    while second:
        first, second = second, first % second
    return first


def fraction_parts(value: NumberLike) -> tuple[bool, int, int]:
    """
    Zerlegt eine Dezimalzahl in ``(negativ, Zähler, Nenner)``.

    Der Bruch ist vollständig gekürzt, Zähler und Nenner sind nicht negativ.
    Beispiel: 0,125 ergibt ``(False, 1, 8)``.
    """
    number = to_decimal(value)
    if not number.is_finite():
        raise ValidationError("Der Wert muss eine gültige Zahl sein.")

    sign, digits, exponent = number.as_tuple()
    numerator = 0
    for digit in digits:
        numerator = numerator * 10 + digit

    shift = int(exponent)
    denominator = 1
    if shift > 0:
        numerator = numerator * 10**shift
    else:
        denominator = 10 ** (-shift)

    divisor = gcd(numerator, denominator)
    is_negative = sign == 1 and numerator != 0
    return is_negative, numerator // divisor, denominator // divisor


def mixed_parts(value: NumberLike) -> tuple[bool, int, int, int]:
    """
    Zerlegt eine Dezimalzahl in einen gemischten Bruch.

    Ergebnis ist ``(negativ, Ganze, Zähler, Nenner)``; 1,5 ergibt ``(False, 1, 1, 2)``.
    """
    negative, numerator, denominator = fraction_parts(value)
    return negative, numerator // denominator, numerator % denominator, denominator


def fraction_text(value: NumberLike, minus: str = "-") -> str:
    """
    Bruchdarstellung als Text, z. B. ``3/4``.

    Werte über 1 erscheinen zusätzlich als gemischter Bruch (``3/2 = 1 1/2``),
    ganze Zahlen ohne Nenner.
    """
    negative, numerator, denominator = fraction_parts(value)
    sign = minus if negative else ""
    whole, remainder = numerator // denominator, numerator % denominator
    if remainder == 0:
        return f"{sign}{whole}"
    simple = f"{sign}{numerator}/{denominator}"
    if whole == 0:
        return simple
    return f"{simple} = {sign}{whole} {remainder}/{denominator}"


def fraction_to_decimal(
    numerator: int, denominator: int, whole: int = 0, negative: bool = False
) -> Decimal:
    """
    Wandelt einen (gemischten) Bruch in eine Dezimalzahl um.

    Gerundet auf sechs signifikante Stellen, z. B. ``fraction_to_decimal(1, 3)`` → 0,333333.
    """
    if denominator == 0:
        raise CalculationError("Division durch 0 ist nicht möglich.")
    if numerator < 0 or denominator < 0 or whole < 0:
        raise ValidationError(
            "Zähler, Nenner und Ganze werden ohne Vorzeichen angegeben."
        )
    value = whole + Decimal(numerator) / Decimal(denominator)
    return round_significant(-value if negative else value)
