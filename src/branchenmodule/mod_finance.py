import json
from datetime import date, datetime
from urllib.request import Request, urlopen

from grundrechner.mod_calcbase import (
    CalculationError,
    CalculationResult,
    CalculatorModule,
    ValidationError,
    format_cents,
    round_cents,
)

CURRENCIES = (
    "EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD", "NZD", "SEK", "NOK", "DKK", "PLN", "CZK",
    "HUF", "RON", "TRY", "CNY", "HKD", "SGD", "KRW", "INR", "BRL", "MXN", "ZAR",
)
STOCKS = (
    "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "AIR.DE", "MUV2.DE", "MBG.DE", "BMW.DE", "VOW3.DE",
    "BAS.DE", "BAYN.DE", "RWE.DE", "DBK.DE", "ADS.DE", "IFX.DE",
)


class FinanceCalculator(CalculatorModule):

    name = "Finanzrechner"

    API_URL = (
        "https://api.frankfurter.app/latest"
    )

    STOCK_API_URL = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
    )

    USER_AGENT = "Mozilla/5.0 (JustForYou-Rechner)"

    def _fetch_stock_chart(self, symbol: str, period: str) -> dict:
        request = Request(
            f"{self.STOCK_API_URL}{symbol}?range={period}&interval=1d",
            headers={"User-Agent": self.USER_AGENT},
        )

        try:

            with urlopen(request, timeout=5) as response:

                data = json.loads(
                    response.read().decode("utf-8")
                )

        except OSError as error:

            raise CalculationError(
                "Der aktuelle Aktienkurs konnte "
                "nicht abgerufen werden."
            ) from error

        except ValueError as error:

            raise CalculationError(
                "Die Antwort der Aktienkurs-API "
                "ist ungültig."
            ) from error

        try:

            return data["chart"]["result"][0]

        except (KeyError, IndexError, TypeError) as error:

            raise CalculationError(
                "Für diese Aktie wurde kein Kurs geliefert."
            ) from error

    def get_stock_history(self, symbol: str) -> list[tuple[date, float]]:
        chart = self._fetch_stock_chart(symbol, "3mo")

        try:

            history = [
                (datetime.fromtimestamp(stamp).date(), float(close))
                for stamp, close in zip(
                    chart["timestamp"],
                    chart["indicators"]["quote"][0]["close"],
                    strict=False,
                )
                if close is not None
            ]

        except (KeyError, IndexError, TypeError, ValueError) as error:

            raise CalculationError(
                "Für diese Aktie liegt kein Kursverlauf vor."
            ) from error

        if len(history) < 2:
            raise CalculationError(
                "Für diese Aktie liegt kein Kursverlauf vor."
            )

        return history

    def get_stock_quote(self, symbol: str) -> CalculationResult:
        chart = self._fetch_stock_chart(symbol, "1d")

        try:

            meta = chart["meta"]
            price = float(meta["regularMarketPrice"])
            previous = float(meta["chartPreviousClose"])
            currency = meta["currency"]

        except (KeyError, IndexError, TypeError, ValueError) as error:

            raise CalculationError(
                "Für diese Aktie wurde kein Kurs geliefert."
            ) from error

        if currency != "EUR" or previous == 0:
            raise CalculationError(
                "Für diese Aktie liegt kein Kurs in Euro vor."
            )

        change = round_cents((price / previous - 1) * 100)

        return CalculationResult(
            value=round_cents(price),
            expression=f"Aktienkurs {symbol}",
            unit="€",
            description="Aktienkurs",
            detail=f"{'+' if change > 0 else ''}{format_cents(change)} %"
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

        except OSError as error:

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
