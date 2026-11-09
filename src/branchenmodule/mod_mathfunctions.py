import re
from decimal import Decimal

from grundrechner.mod_calcbase import (
    CalculationError,
    CalculationResult,
    CalculatorModule,
    ValidationError,
    round_significant,
)

MAX_FACTORIAL = 170
MAX_PRIME_LIMIT = 1_000_000


class MathFunctions(CalculatorModule):
    name = "Mathematische Funktionen"

    def power_value(self, base: float, exponent: float) -> float:
        if base == 0 and exponent < 0:
            raise ValidationError("0 kann nicht mit einem negativen Exponenten potenziert werden.")
        if base < 0 and exponent % 1 != 0:
            raise ValidationError(
                "Eine negative Basis ist nur mit ganzzahligem Exponenten definiert."
            )

        try:
            return base ** exponent
        except OverflowError as error:
            raise CalculationError(
                "Das Ergebnis ist zu groß und kann nicht dargestellt werden."
            ) from error

    def power(self, base: float, exponent: float) -> CalculationResult:
        if not self._is_finite(base):
            raise ValidationError("Die Basis muss eine gültige Zahl sein.")
        if not self._is_finite(exponent):
            raise ValidationError("Der Exponent muss eine gültige Zahl sein.")

        return CalculationResult(
            value=round_significant(self.power_value(base, exponent)),
            expression=f"{base}^{exponent}",
            description="Potenz",
        )

    def square_root(self, value: float) -> float:
        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")
        if value < 0:
            raise ValidationError("Die Quadratwurzel einer negativen Zahl ist nicht definiert.")

        if value == 0:
            return 0.0

        approximation = value if value >= 1 else 1.0
        for _ in range(2000):
            next_value = (approximation + value / approximation) / 2
            if abs(next_value - approximation) <= 1e-15 * next_value:
                return next_value
            approximation = next_value
        return approximation

    def sqrt(self, value: float) -> CalculationResult:
        return CalculationResult(
            value=round_significant(self.square_root(value)),
            expression=f"√({value})",
            description="Quadratwurzel",
        )

    def factorial(self, value: float) -> CalculationResult:
        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")
        if value < 0:
            raise ValidationError("Die Fakultät ist nur für nicht-negative ganze Zahlen definiert.")
        if value != int(value):
            raise ValidationError("Die Fakultät ist nur für ganze Zahlen definiert.")
        if value > MAX_FACTORIAL:
            raise ValidationError(
                f"Die Fakultät ist nur bis {MAX_FACTORIAL}! darstellbar."
            )

        number = int(value)
        result = 1
        for i in range(2, number + 1):
            result *= i

        return CalculationResult(
            value=float(result),
            expression=f"{number}!",
            description="Fakultät",
        )

    def fraction_to_decimal(self, text: str) -> CalculationResult:
        """
        Erwartet:
        - 'a/b'
        - 'x[a/b]' für gemischte Brüche
        """
        if text is None or not str(text).strip():
            raise ValidationError("Es wurde kein Bruch übergeben.")

        text = str(text).strip().replace(",", ".")

        mixed = re.fullmatch(r"(-?\d+)\[(\d+)/(\d+)\]", text)
        if mixed:
            whole = int(mixed.group(1))
            num = int(mixed.group(2))
            den = int(mixed.group(3))
            if den == 0:
                raise ValidationError("Der Nenner darf nicht 0 sein.")

            sign = -1 if whole < 0 else 1
            value = sign * (abs(whole) + num / den)

            return CalculationResult(
                value=round_significant(value),
                expression=text,
                description="Bruch in Dezimalzahl",
            )

        simple = re.fullmatch(r"(-?\d+)/(\d+)", text)
        if simple:
            num = int(simple.group(1))
            den = int(simple.group(2))
            if den == 0:
                raise ValidationError("Der Nenner darf nicht 0 sein.")

            value = num / den
            return CalculationResult(
                value=round_significant(value),
                expression=text,
                description="Bruch in Dezimalzahl",
            )

        raise ValidationError("Ungültiger Bruch. Erwartet wird a/b oder x[a/b].")

    @staticmethod
    def _gcd(first: int, second: int) -> int:
        while second:
            first, second = second, first % second
        return first

    def fraction_parts(self, value: float) -> tuple[bool, int, int]:
        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")

        negative, digits, exponent = Decimal(str(value)).as_tuple()
        numerator = 0
        for digit in digits:
            numerator = numerator * 10 + digit

        denominator = 1
        for _ in range(abs(int(exponent))):
            if int(exponent) > 0:
                numerator *= 10
            else:
                denominator *= 10

        divisor = self._gcd(numerator, denominator)
        return bool(negative) and numerator != 0, numerator // divisor, denominator // divisor

    def primes(self, lower: int, upper: int) -> CalculationResult:
        if lower < 0 or upper < 0:
            raise ValidationError("Die Grenzen dürfen nicht negativ sein.")
        if lower > upper:
            raise ValidationError("Die Untergrenze darf nicht über der Obergrenze liegen.")
        if upper > MAX_PRIME_LIMIT:
            raise ValidationError(f"Die Obergrenze darf höchstens {MAX_PRIME_LIMIT} sein.")

        sieve = bytearray([1]) * (upper + 2)
        sieve[0] = sieve[1] = 0
        candidate = 2
        while candidate * candidate <= upper:
            if sieve[candidate]:
                multiples = range(candidate * candidate, upper + 1, candidate)
                sieve[multiples.start:multiples.stop:multiples.step] = bytes(len(multiples))
            candidate += 1

        found = [number for number in range(max(lower, 2), upper + 1) if sieve[number]]
        return CalculationResult(
            value=float(len(found)),
            expression=f"Primzahlen von {lower} bis {upper}",
            description="Primzahlen",
            detail=", ".join(map(str, found)) if found else "keine",
        )

    def decimal_to_fraction(self, value: float) -> CalculationResult:
        negative, numerator, denominator = self.fraction_parts(value)

        whole = numerator // denominator
        remainder = numerator % denominator
        sign = "-" if negative else ""
        numerator = -numerator if negative else numerator

        if remainder == 0:
            expression = f"{value} = {numerator}/{denominator}"
        elif whole == 0:
            expression = f"{value} = {numerator}/{denominator}"
        else:
            expression = f"{value} = {sign}{whole}[{remainder}/{denominator}]"

        return CalculationResult(
            value=value,
            expression=expression,
            description="Dezimalzahl in Bruch",
        )

    def toggle_fraction_decimal(self, text: str) -> CalculationResult:
        """
        Erkennt automatisch:
        - Dezimalzahl -> Bruch
        - Bruch x[a/b] oder a/b -> Dezimalzahl
        """
        text = str(text).strip().replace(",", ".")

        if "[" in text and "]" in text:
            return self.fraction_to_decimal(text)

        if "/" in text:
            return self.fraction_to_decimal(text)

        try:
            value = float(text)
        except ValueError:
            raise ValidationError("Die Eingabe ist weder Zahl noch Bruch.")

        return self.decimal_to_fraction(value)

    @staticmethod
    def _is_finite(value: float) -> bool:
        return (
            value == value
            and value != float("inf")
            and value != float("-inf")
        )

    def calculate(self, function: str, value: float, second_value: float | None = None) -> CalculationResult:
        if function == "power":
            if second_value is None:
                raise ValidationError("Für eine Potenz wird ein Exponent benötigt.")
            return self.power(value, second_value)

        if function == "sqrt":
            return self.sqrt(value)

        if function == "factorial":
            return self.factorial(value)

        if function == "decimal_to_fraction":
            return self.decimal_to_fraction(value)

        raise ValidationError(f"Unbekannte mathematische Funktion: {function}")