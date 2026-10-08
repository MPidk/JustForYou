from grundrechner.mod_calcbase import (
    CalculatorModule,
    CalculationResult,
    ValidationError,
)


class MathFunctions(CalculatorModule):
    """
    Mathematische Zusatzfunktionen des Grundrechners.

    Unterstützte Funktionen:
        x^n
        sqrt(x)
        x!
    """

    name = "Mathematische Funktionen"

    def power(
        self,
        base: float,
        exponent: float
    ) -> CalculationResult:

        if not self._is_finite(base):
            raise ValidationError("Die Basis muss eine gültige Zahl sein.")

        if not self._is_finite(exponent):
            raise ValidationError("Der Exponent muss eine gültige Zahl sein.")

        # 0 hoch negative Zahl ist nicht definiert.
        if base == 0 and exponent < 0:
            raise ValidationError(
                "0 kann nicht mit einem negativen Exponenten potenziert werden."
            )

        result = base ** exponent

        return CalculationResult(
            value=round(result, 6),
            expression=f"{base}^{exponent}",
            description="Potenz"
        )

    def sqrt(self, value: float) -> CalculationResult:

        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")

        if value < 0:
            raise ValidationError(
                "Die Quadratwurzel einer negativen Zahl ist nicht definiert."
            )

        if value == 0:
            result = 0.0
        else:
            # Newton-Verfahren
            approximation = value

            for _ in range(100):
                next_value = (
                    approximation + value / approximation
                ) / 2

                if abs(next_value - approximation) < 1e-12:
                    approximation = next_value
                    break

                approximation = next_value

            result = approximation

        return CalculationResult(
            value=round(result, 6),
            expression=f"√({value})",
            description="Quadratwurzel"
        )

    def factorial(self, value: float) -> CalculationResult:

        if not self._is_finite(value):
            raise ValidationError("Der Wert muss eine gültige Zahl sein.")

        if value < 0:
            raise ValidationError(
                "Die Fakultät ist nur für nicht-negative ganze Zahlen definiert."
            )

        if value != int(value):
            raise ValidationError(
                "Die Fakultät ist nur für ganze Zahlen definiert."
            )

        number = int(value)

        result = 1

        for i in range(2, number + 1):
            result *= i

        return CalculationResult(
            value=float(result),
            expression=f"{number}!",
            description="Fakultät"
        )

    @staticmethod
    def _is_finite(value: float) -> bool:
        """
        Eigene Prüfung auf NaN/Infinity ohne math-Modul.
        """
        return (
            value == value
            and value != float("inf")
            and value != float("-inf")
        )

    def calculate(self, function: str, value: float,
                  second_value: float | None = None) -> CalculationResult:

        if function == "power":
            if second_value is None:
                raise ValidationError(
                    "Für eine Potenz wird ein Exponent benötigt."
                )

            return self.power(value, second_value)

        if function == "sqrt":
            return self.sqrt(value)

        if function == "factorial":
            return self.factorial(value)

        raise ValidationError(
            f"Unbekannte mathematische Funktion: {function}"
        )
