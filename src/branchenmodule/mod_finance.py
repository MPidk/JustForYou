"""
Branchenmodul Finanzrechner: Währungsumrechnung und Aktienkurs (/F700/, /F710/).

Beide Funktionen greifen auf kostenfreie Web-APIs zu und laufen deshalb im
Hintergrund (``background=True``). Nach 5 s ohne Antwort gibt es eine
Fehlermeldung (/L100/).
"""

import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from time import monotonic
from typing import Any
from urllib.request import Request, urlopen

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculationError,
    CalculatorError,
    FunctionResult,
    ParameterDef,
    ResultItem,
    Series,
    format_cents,
    format_number,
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
EXCHANGE_API_URL = "https://api.frankfurter.dev/v1/latest"
STOCK_API_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
USER_AGENT = "Mozilla/5.0 (JustForYou-Rechner)"
TIMEOUT = 5.0
MAX_AMOUNT = Decimal("999999999999.99")
HUNDRED = Decimal(100)

QUELLWAEHRUNG = ParameterDef("Quellwährung", choices=CURRENCIES)
ZIELWAEHRUNG = ParameterDef("Zielwährung", choices=CURRENCIES)
BETRAG = ParameterDef("Betrag", minimum=0, maximum=MAX_AMOUNT)
AKTIE = ParameterDef("Aktie", choices=STOCKS)


def _fetch_json(request: Request | str, timeout: float, failure: str) -> Any:
    if timeout <= 0:
        raise CalculationError(f"{failure} (Zeitüberschreitung nach {TIMEOUT:g} s).")
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"), parse_float=Decimal)
    except OSError as error:
        raise CalculationError(f"{failure}.") from error
    except ValueError as error:
        raise CalculationError(f"{failure}: Die Antwort ist ungültig.") from error


def exchange_rate(source: str, target: str, timeout: float = TIMEOUT) -> Decimal:
    """Aktueller Wechselkurs; bei gleicher Währung 1 ohne Netzzugriff."""
    if source == target:
        return Decimal(1)
    data = _fetch_json(
        f"{EXCHANGE_API_URL}?from={source}&to={target}",
        timeout,
        "Der aktuelle Wechselkurs konnte nicht abgerufen werden",
    )
    try:
        return Decimal(str(data["rates"][target]))
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        raise CalculationError(
            "Für die gewünschte Währung wurde kein Wechselkurs geliefert."
        ) from error


def _stock_chart(symbol: str, period: str, timeout: float) -> Any:
    request = Request(
        f"{STOCK_API_URL}{symbol}?range={period}&interval=1d",
        headers={"User-Agent": USER_AGENT},
    )
    data = _fetch_json(request, timeout, "Der aktuelle Aktienkurs konnte nicht abgerufen werden")
    try:
        return data["chart"]["result"][0]
    except (KeyError, IndexError, TypeError) as error:
        raise CalculationError("Für diese Aktie wurde kein Kurs geliefert.") from error


def stock_quote(symbol: str, timeout: float = TIMEOUT) -> tuple[Decimal, Decimal]:
    """Kurs in € und Tagesentwicklung in % gegenüber dem Vortagesschluss."""
    chart = _stock_chart(symbol, "1d", timeout)
    try:
        meta = chart["meta"]
        price = Decimal(str(meta["regularMarketPrice"]))
        previous = Decimal(str(meta["chartPreviousClose"]))
        currency = meta["currency"]
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        raise CalculationError("Für diese Aktie wurde kein Kurs geliefert.") from error
    if currency != "EUR" or previous == 0:
        raise CalculationError("Für diese Aktie liegt kein Kurs in Euro vor.")
    return round_cents(price), round_cents((price / previous - 1) * HUNDRED)


def stock_history(symbol: str, timeout: float = TIMEOUT) -> list[tuple[date, Decimal]]:
    """Schlusskurse der letzten drei Monate für das Kursdiagramm."""
    chart = _stock_chart(symbol, "3mo", timeout)
    try:
        history = [
            (datetime.fromtimestamp(stamp).date(), Decimal(str(close)))
            for stamp, close in zip(
                chart["timestamp"],
                chart["indicators"]["quote"][0]["close"],
                strict=False,
            )
            if close is not None
        ]
    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        OSError,
        OverflowError,
        ArithmeticError,
    ) as error:
        raise CalculationError("Für diese Aktie liegt kein Kursverlauf vor.") from error
    if len(history) < 2:
        raise CalculationError("Für diese Aktie liegt kein Kursverlauf vor.")
    return history


def _adjust_amount(
    index: int, values: Sequence[Decimal], parameter: ParameterDef
) -> ParameterDef:
    if index != 2 or not values:
        return parameter
    choice = int(values[0])
    if not 0 <= choice < len(CURRENCIES):
        return parameter
    return replace(parameter, unit=CURRENCIES[choice])


def _waehrung(values: Sequence[Decimal]) -> FunctionResult:
    source, target = CURRENCIES[int(values[0])], CURRENCIES[int(values[1])]
    amount = values[2]
    rate = exchange_rate(source, target)
    converted = round_cents(amount * rate)
    target_text = f"{format_cents(converted)} {target}"
    rate_text = f"1 {source} = {format_number(rate)} {target}"
    result = target_text if source == target else f"{target_text} (Kurs {rate_text})"
    return FunctionResult(
        f"Währung: {format_cents(amount)} {source} in {target}",
        result,
        converted,
        items=(
            ResultItem("Zielbetrag", target_text, converted),
            ResultItem("Wechselkurs", rate_text, rate),
        ),
    )


def _aktienkurs(values: Sequence[Decimal]) -> FunctionResult:
    symbol = STOCKS[int(values[0])]
    deadline = monotonic() + TIMEOUT
    price, change = stock_quote(symbol, deadline - monotonic())
    try:
        history = stock_history(symbol, deadline - monotonic())
    except CalculatorError:
        series = None
    else:
        series = Series(f"{symbol} · Schlusskurs in €, letzte 3 Monate", tuple(history), "€")
    price_text = f"{format_cents(price)} €"
    change_text = f"{'+' if change > 0 else ''}{format_cents(change)} %"
    return FunctionResult(
        f"Aktienkurs: {symbol}",
        f"Kurs {price_text}; Tagesentwicklung {change_text}",
        price,
        items=(
            ResultItem("Kurs", price_text, price),
            ResultItem("Tagesentwicklung", change_text, change),
        ),
        series=series,
    )


FUNCTIONS = (
    BranchFunction(
        key="waehrung",
        title="Währungsumrechnung",
        description="Betrag mit aktuellem Wechselkurs umrechnen",
        help_text=(
            "Der aktuelle Referenzkurs der Europäischen Zentralbank wird über eine "
            "kostenfreie Schnittstelle abgerufen (Internet nötig, höchstens 5 s). "
            "Zielbetrag gleich Betrag mal Wechselkurs, auf zwei Nachkommastellen gerundet. "
            "Bei gleicher Quell- und Zielwährung ist der Kurs 1, dann wird nichts abgerufen."
        ),
        parameters=(QUELLWAEHRUNG, ZIELWAEHRUNG, BETRAG),
        compute=_waehrung,
        example=((CURRENCIES.index("EUR"), CURRENCIES.index("EUR"), 100), 100),
        adjust=_adjust_amount,
        background=True,
    ),
    BranchFunction(
        key="aktienkurs",
        title="Aktienkurs",
        description="Aktueller Kurs in € mit Tagesentwicklung",
        help_text=(
            "Der aktuelle Kurs und der Schlusskurs des Vortags werden über eine kostenfreie "
            "Schnittstelle abgerufen (Internet nötig, höchstens 5 s). Die Tagesentwicklung "
            "in Prozent ist (aktueller Kurs geteilt durch Vortagesschluss minus 1) mal 100. "
            "Zusätzlich wird der Kursverlauf der letzten drei Monate als Diagramm gezeigt."
        ),
        parameters=(AKTIE,),
        compute=_aktienkurs,
        background=True,
        shows_series=True,
    ),
)


class FinanceModule(BranchModule):
    """Finanzrechner mit Online-Kursen."""

    key = "mod_finance"
    title = "Finanzrechner"
    history_name = "Finanzrechner"
    order = 60

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        return FUNCTIONS


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``FinanceModule``."""
    return FinanceModule()
