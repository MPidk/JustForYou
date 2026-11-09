import re
from fractions import Fraction

from grundrechner.mod_calcbase import (
    CalculationResult,
    CalculatorModule,
    ValidationError,
)


class MathFunctions(CalculatorModule):
    name = "Mathematische Funktionen"

    def power(self, base: float, exponent: float) -> CalculationResult:
        if not self._is_finite(base):
            raise ValidationError("Die Basis muss eine gültige Zahl sein.")
        if not self._is_finite(exponent):
            raise ValidationError("Der Exponent muss eine gültige Zahl sein.")

        if base == 0 and exponent < 0:
            raise ValidationError("0 kann nicht mit einem negativen Exponenten potenziert werden.")

        result = base ** exponent
        return CalculationResult(
            value=round(result, 6),
            expression=f"{base}^{exponent}",
            description="Potenz",
        )

    def sqrt(self, value: float) -> CalculationResult:
        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")
        if value < 0:
            raise ValidationError("Die Quadratwurzel einer negativen Zahl ist nicht definiert.")

        if value == 0:
            result = 0.0
        else:
            approximation = value
            for _ in range(100):
                next_value = (approximation + value / approximation) / 2
                if abs(next_value - approximation) < 1e-12:
                    approximation = next_value
                    break
                approximation = next_value
            result = approximation

        return CalculationResult(
            value=round(result, 6),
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
                value=round(value, 6),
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
                value=round(value, 6),
                expression=text,
                description="Bruch in Dezimalzahl",
            )

        raise ValidationError("Ungültiger Bruch. Erwartet wird a/b oder x[a/b].")

    def decimal_to_fraction(self, value: float) -> CalculationResult:
        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")

        frac = Fraction(value).limit_denominator(1_000_000)

        numerator = frac.numerator
        denominator = frac.denominator

        whole = abs(numerator) // denominator
        remainder = abs(numerator) % denominator
        sign = "-" if numerator < 0 else ""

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