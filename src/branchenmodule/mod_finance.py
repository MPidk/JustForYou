import json
from urllib.request import urlopen
from urllib.error import URLError

from grundrechner.mod_calcbase import (
    CalculatorModule,
    CalculationResult,
    ValidationError,
    CalculationError,
)


class FinanceCalculator(CalculatorModule):

    name = "Finanzrechner"

    API_URL = (
        "https://api.frankfurter.app/latest"
    )

    def calculate(
        self,
        quellwaehrung: str,
        quellbetrag: float,
        zielwaehrung: str,
        zielbetrag: float | None = None
    ) -> CalculationResult:

        quellwaehrung = (
            quellwaehrung.strip().upper()
        )

        zielwaehrung = (
            zielwaehrung.strip().upper()
        )

        if not quellwaehrung:
            raise ValidationError(
                "Quellwährung fehlt."
            )

        if not zielwaehrung:
            raise ValidationError(
                "Zielwährung fehlt."
            )

        if quellbetrag < 0:
            raise ValidationError(
                "Der Quellbetrag darf nicht negativ sein."
            )

        if quellwaehrung == zielwaehrung:

            calculated = quellbetrag

        else:

            rate = self.get_exchange_rate(
                quellwaehrung,
                zielwaehrung
            )

            calculated = (
                quellbetrag * rate
            )

        return CalculationResult(
            value=round(calculated, 6),
            expression=(
                f"{quellbetrag:.6f} "
                f"{quellwaehrung} -> "
                f"{zielwaehrung}"
            ),
            unit=zielwaehrung,
            description="Währungsumrechnung"
        )

    def convert(
        self,
        source_currency: str,
        amount: float,
        target_currency: str
    ) -> float:

        return self.calculate(
            source_currency,
            amount,
            target_currency
        ).value

    def get_exchange_rate(
        self,
        source_currency: str,
        target_currency: str
    ) -> float:

        source_currency = (
            source_currency.upper()
        )

        target_currency = (
            target_currency.upper()
        )

        if source_currency == target_currency:
            return 1.0

        url = (
            f"{self.API_URL}"
            f"?from={source_currency}"
            f"&to={target_currency}"
        )

        try:

            with urlopen(url, timeout=5) as response:

                data = json.loads(
                    response.read().decode("utf-8")
                )

        except URLError as error:

            raise CalculationError(
                "Der aktuelle Wechselkurs konnte "
                "nicht abgerufen werden."
            ) from error

        except (ValueError, KeyError) as error:

            raise CalculationError(
                "Die Antwort der Wechselkurs-API "
                "ist ungültig."
            ) from error

        try:

            return float(
                data["rates"][target_currency]
            )

        except (KeyError, TypeError, ValueError) as error:

            raise CalculationError(
                "Für die gewünschte Währung wurde "
                "kein Wechselkurs geliefert."
            ) from error
