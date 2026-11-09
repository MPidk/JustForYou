from grundrechner.mod_calcbase import (
    CalculationResult,
    CalculatorModule,
    ValidationError,
    format_euro,
    round_cents,
    round_significant,
)

PERCENT_ADD = "%dazu"
PERCENT_SUBTRACT = "%weg"
PERCENT_OF = "%davon"
PERCENT_RATE = "%Satz"
GROSS_FROM_NET = "Brutto aus Netto"
NET_FROM_GROSS = "Netto aus Brutto"

PERCENT_OPERATORS = (
    PERCENT_ADD,
    PERCENT_SUBTRACT,
    PERCENT_OF,
    PERCENT_RATE,
    GROSS_FROM_NET,
    NET_FROM_GROSS,
)


class PercentCalculator(CalculatorModule):

    name = "Prozentrechner"

    def calculate(
        self,
        operator: str,
        first: float,
        second: float
    ) -> CalculationResult:

        if first < 0 or second < 0:
            raise ValidationError(
                "Negative Werte sind in der Prozentrechnung nicht erlaubt."
            )

        if operator == PERCENT_ADD:
            return self._percent(first * (1 + second / 100), operator)

        if operator == PERCENT_SUBTRACT:
            if second > 100:
                raise ValidationError(
                    "Der Prozentsatz darf hier höchstens 100 % sein."
                )

            return self._percent(first * (1 - second / 100), operator)

        if operator == PERCENT_OF:
            return self._percent(first * second / 100, operator)

        if operator == PERCENT_RATE:
            if first == 0:
                raise ValidationError(
                    "Der Grundwert muss größer als 0 sein."
                )

            return self._percent(second / first * 100, operator, "%")

        if operator == GROSS_FROM_NET:
            return self._gross_from_net(first, second)

        if operator == NET_FROM_GROSS:
            return self._net_from_gross(first, second)

        raise ValidationError(
            f"Unbekannte Prozentfunktion: {operator}"
        )

    @staticmethod
    def _percent(
        value: float,
        operator: str,
        unit: str | None = None
    ) -> CalculationResult:

        return CalculationResult(
            value=round_significant(value),
            expression=operator,
            unit=unit,
            description="Prozentrechnung"
        )

    @staticmethod
    def _gross_from_net(net: float, rate: float) -> CalculationResult:
        tax = round_cents(net * rate / 100)
        gross = round_cents(net + tax)

        return CalculationResult(
            value=gross,
            expression=GROSS_FROM_NET,
            unit="€",
            description="Bruttopreis",
            detail=f"MwSt {format_euro(tax)}"
        )

    @staticmethod
    def _net_from_gross(gross: float, rate: float) -> CalculationResult:
        net = round_cents(gross / (1 + rate / 100))
        tax = round_cents(gross - net)

        return CalculationResult(
            value=net,
            expression=NET_FROM_GROSS,
            unit="€",
            description="Nettopreis",
            detail=f"MwSt {format_euro(tax)}"
        )
