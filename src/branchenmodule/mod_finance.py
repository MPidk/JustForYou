"""
Branchenmodul Finanzrechner: Währungsumrechnung und Aktienkurs (/F700/, /F710/).

Beide Funktionen greifen auf kostenfreie Web-APIs zu und laufen deshalb im
Hintergrund (``background=True``). Nach 5 s ohne Antwort gibt es eine
Fehlermeldung (/L100/). Währungen sind alle 30 mit Referenzkurs der EZB; die
Aktie wird über die Suche von Yahoo Finance gewählt (``search_stocks``).
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from time import monotonic
from typing import Any
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculationError,
    CalculatorError,
    FunctionResult,
    ParameterDef,
    ResultItem,
    SearchHit,
    Series,
    ValidationError,
    decode_code,
    encode_code,
    format_cents,
    format_number,
    round_cents,
)

CURRENCY_NAMES = {
    "EUR": "Euro",
    "USD": "US-Dollar",
    "GBP": "Britisches Pfund",
    "CHF": "Schweizer Franken",
    "JPY": "Japanischer Yen",
    "CAD": "Kanadischer Dollar",
    "AUD": "Australischer Dollar",
    "NZD": "Neuseeland-Dollar",
    "SEK": "Schwedische Krone",
    "NOK": "Norwegische Krone",
    "DKK": "Dänische Krone",
    "PLN": "Polnischer Złoty",
    "CZK": "Tschechische Krone",
    "HUF": "Ungarischer Forint",
    "RON": "Rumänischer Leu",
    "TRY": "Türkische Lira",
    "CNY": "Chinesischer Yuan",
    "HKD": "Hongkong-Dollar",
    "SGD": "Singapur-Dollar",
    "KRW": "Südkoreanischer Won",
    "INR": "Indische Rupie",
    "BRL": "Brasilianischer Real",
    "MXN": "Mexikanischer Peso",
    "ZAR": "Südafrikanischer Rand",
    "IDR": "Indonesische Rupiah",
    "ILS": "Israelischer Schekel",
    "ISK": "Isländische Krone",
    "MYR": "Malaysischer Ringgit",
    "PHP": "Philippinischer Peso",
    "THB": "Thailändischer Baht",
}
CURRENCIES = tuple(CURRENCY_NAMES)
CURRENCY_LABELS = tuple(f"{code} · {name}" for code, name in CURRENCY_NAMES.items())
MINOR_UNITS = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}
SHOW_CHOICES = ("in Euro", "in Handelswährung")
SHOW_EURO = 0
STOCK_TYPES = ("EQUITY",)
SEARCH_RESULTS = 20
EXCHANGE_API_URL = "https://api.frankfurter.dev/v1/latest"
STOCK_API_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
SEARCH_API_URL = "https://query1.finance.yahoo.com/v1/finance/search"
USER_AGENT = "Mozilla/5.0 (JustForYou-Rechner)"
TIMEOUT = 5.0
MAX_AMOUNT = Decimal("999999999999.99")
HUNDRED = Decimal(100)
NO_QUOTE = "Für diese Aktie wurde kein Kurs geliefert."
NO_HISTORY = "Für diese Aktie liegt kein Kursverlauf vor."
HISTORY_ERRORS = (
    AttributeError,
    KeyError,
    IndexError,
    TypeError,
    ValueError,
    OSError,
    OverflowError,
    ArithmeticError,
)


@dataclass(frozen=True)
class StockQuote:
    """Kurs und Vortagesschluss in der Handelswährung (Pence usw. schon in Pfund umgerechnet)."""

    price: Decimal
    previous: Decimal
    currency: str
    name: str


def _fetch_json(request: Request | str, timeout: float, failure: str) -> Any:
    """JSON von einer Web-Adresse laden; Fehler als CalculationError melden."""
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


def _yahoo(url: str) -> Request:
    """Anfrage an Yahoo mit eigenem User-Agent bauen."""
    return Request(url, headers={"User-Agent": USER_AGENT})


def search_stocks(text: str, timeout: float = TIMEOUT) -> tuple[SearchHit, ...]:
    """
    Yahoo-Such-API per URL-Query; nur Aktien mit kodierbarem Kürzel, ohne Doppelte, als SearchHit.

    Nur Aktien, deren Kürzel sich verschlüsseln lässt; Anzeige „Name · Kürzel · Börse“.
    """
    query = text.strip()
    if not query:
        return ()
    data = _fetch_json(_search_request(query), timeout, "Die Aktiensuche ist fehlgeschlagen")
    quotes = _quotes_from(data)
    hits: list[SearchHit] = []
    known_symbols: set[str] = set()
    for found in quotes:
        hit = _stock_hit(found)
        if hit is None or hit.code in known_symbols:
            continue
        known_symbols.add(hit.code)
        hits.append(hit)
    return tuple(hits)


def _search_request(query: str) -> Request:
    """Anfrage an die Yahoo-Suche: bis zu ``SEARCH_RESULTS`` Kurse, keine News und Listen."""
    parameters = urlencode(
        {"q": query, "quotesCount": SEARCH_RESULTS, "newsCount": 0, "listsCount": 0}
    )
    return _yahoo(f"{SEARCH_API_URL}?{parameters}")


def _quotes_from(data: Any) -> list[Any]:
    """Liste ``quotes`` aus der Suchantwort; Fehler, wenn die Antwort anders aufgebaut ist."""
    quotes = None
    if isinstance(data, dict):
        quotes = data.get("quotes")
    if not isinstance(quotes, list):
        raise CalculationError("Die Aktiensuche ist fehlgeschlagen: Die Antwort ist ungültig.")
    return quotes


def _stock_hit(found: Any) -> SearchHit | None:
    """Treffer zu einem Eintrag der Suche; None bei Nicht-Aktien und unbrauchbarem Kürzel."""
    if not isinstance(found, dict):
        return None
    if found.get("quoteType") not in STOCK_TYPES:
        return None
    symbol = str(found.get("symbol", ""))
    try:
        encode_code(symbol)
    except ValidationError:
        return None
    name = _clean_spaces(found.get("longname") or found.get("shortname"))
    place = str(found.get("exchDisp") or found.get("exchange") or "")
    parts = [part for part in (name, symbol, place) if part]
    return SearchHit(symbol, " · ".join(parts))


def _clean_spaces(text: Any) -> str:
    """Text ohne doppelte, führende und folgende Leerzeichen; leer bei None."""
    words = str(text or "").split()
    return " ".join(words)


def _stock_chart(symbol: str, period: str, timeout: float) -> Any:
    """Kursdaten einer Aktie für den Zeitraum bei Yahoo abrufen."""
    url = f"{STOCK_API_URL}{quote(symbol, safe='.-')}?range={period}&interval=1d"
    failure = "Der aktuelle Aktienkurs konnte nicht abgerufen werden"
    data = _fetch_json(_yahoo(url), timeout, failure)
    try:
        return data["chart"]["result"][0]
    except (KeyError, IndexError, TypeError) as error:
        raise CalculationError(NO_QUOTE) from error


def _main_unit(currency: str) -> tuple[str, int]:
    """Währung und Teiler; Yahoo liefert z. B. Londoner Kurse in Pence („GBp“)."""
    return MINOR_UNITS.get(currency, (currency, 1))


def stock_quote(symbol: str, timeout: float = TIMEOUT) -> StockQuote:
    """Aktueller Kurs und Vortagesschluss in der Handelswährung."""
    chart = _stock_chart(symbol, "1d", timeout)
    try:
        meta = chart["meta"]
        currency, divisor = _main_unit(str(meta["currency"]))
        price = Decimal(str(meta["regularMarketPrice"])) / divisor
        previous = Decimal(str(meta["chartPreviousClose"])) / divisor
        name = _clean_spaces(meta.get("longName") or meta.get("shortName"))
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        raise CalculationError(NO_QUOTE) from error
    if not currency or previous <= 0 or not price.is_finite():
        raise CalculationError(NO_QUOTE)
    return StockQuote(price, previous, currency, name)


def stock_history(symbol: str, timeout: float = TIMEOUT) -> list[tuple[date, Decimal]]:
    """Schlusskurse der letzten drei Monate in der Handelswährung für das Kursdiagramm."""
    chart = _stock_chart(symbol, "3mo", timeout)
    try:
        history = _closing_prices(chart)
    except HISTORY_ERRORS as error:
        raise CalculationError(NO_HISTORY) from error
    if len(history) < 2:
        raise CalculationError(NO_HISTORY)
    return history


def _closing_prices(chart: Any) -> list[tuple[date, Decimal]]:
    """Paare (Tag, Schlusskurs) aus den Kursdaten; Tage ohne Schlusskurs fehlen."""
    meta = chart.get("meta") or {}
    _currency, divisor = _main_unit(str(meta.get("currency", "")))
    stamps = chart["timestamp"]
    closes = chart["indicators"]["quote"][0]["close"]
    history: list[tuple[date, Decimal]] = []
    for stamp, close in zip(stamps, closes, strict=False):
        if close is None:
            continue
        day = datetime.fromtimestamp(stamp).date()
        price = Decimal(str(close)) / divisor
        history.append((day, price))
    return history


def _adjust_amount(
    index: int, values: Sequence[Decimal], parameter: ParameterDef
) -> ParameterDef:
    """Einheit des Betragsfelds an die gewählte Ausgangswährung anpassen."""
    if index != 2 or not values:
        return parameter
    choice = int(values[0])
    if not 0 <= choice < len(CURRENCIES):
        return parameter
    return replace(parameter, unit=CURRENCIES[choice])


def _waehrung(values: Sequence[Decimal]) -> FunctionResult:
    """Betrag mit dem aktuellen EZB-Kurs in die Zielwährung umrechnen."""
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


def _unit(currency: str) -> str:
    """Währungscode als Einheit, Euro als „€“."""
    return "€" if currency == "EUR" else currency


def _euro_rate(currency: str, timeout: float) -> Decimal:
    """Kurs von ``currency`` in Euro; Fehler, wenn die EZB die Währung nicht führt."""
    if currency not in CURRENCIES:
        raise CalculationError(
            f"Für {currency} gibt es keinen Referenzkurs der EZB. "
            f"Bitte „{SHOW_CHOICES[1 - SHOW_EURO]}“ wählen."
        )
    return exchange_rate(currency, "EUR", timeout)


def _aktienkurs(values: Sequence[Decimal]) -> FunctionResult:
    """Yahoo-Kurs mit gemeinsamer Frist, ggf. in Euro, Änderung zum Vortag, 3-Monats-Reihe."""
    symbol = decode_code(values[0])
    deadline = monotonic() + TIMEOUT
    stock = stock_quote(symbol, deadline - monotonic())
    currency = stock.currency
    rate = Decimal(1)
    wants_euro = int(values[1]) == SHOW_EURO
    if wants_euro and currency != "EUR":
        rate = _euro_rate(currency, deadline - monotonic())
        currency = "EUR"
    unit = _unit(currency)
    label = f"{stock.name} ({symbol})" if stock.name else symbol
    price = round_cents(stock.price * rate)
    change = round_cents((stock.price / stock.previous - 1) * HUNDRED)
    series = _history_series(symbol, rate, unit, deadline - monotonic())
    price_text = f"{format_cents(price)} {unit}"
    change_text = _change_text(change)
    items = [
        ResultItem("Kurs", price_text, price),
        ResultItem("Tagesentwicklung", change_text, change),
    ]
    if currency != stock.currency:
        rate_text = f"1 {stock.currency} = {format_number(rate)} EUR"
        items.append(ResultItem("Wechselkurs", rate_text, rate))
    return FunctionResult(
        f"Aktienkurs: {label}",
        f"Kurs {price_text}; Tagesentwicklung {change_text}",
        price,
        items=tuple(items),
        series=series,
    )


def _history_series(symbol: str, rate: Decimal, unit: str, timeout: float) -> Series | None:
    """Kursverlauf als Zeitreihe, mit ``rate`` umgerechnet; None, wenn es keinen gibt."""
    try:
        history = stock_history(symbol, timeout)
    except CalculatorError:
        return None
    if rate == 1:
        points = tuple(history)
    else:
        points = tuple((day, round_cents(close * rate)) for day, close in history)
    return Series(f"{symbol} · Schlusskurs in {unit}, letzte 3 Monate", points, unit)


def _change_text(change: Decimal) -> str:
    """Tagesänderung in Prozent mit Vorzeichen, z. B. „+1,25 %“."""
    sign = "+" if change > 0 else ""
    return f"{sign}{format_cents(change)} %"


QUELLWAEHRUNG = ParameterDef("Quellwährung", choices=CURRENCY_LABELS)
ZIELWAEHRUNG = ParameterDef("Zielwährung", choices=CURRENCY_LABELS)
BETRAG = ParameterDef("Betrag", minimum=0, maximum=MAX_AMOUNT)
AKTIE = ParameterDef("Aktie", search=search_stocks)
ANZEIGE = ParameterDef("Kurs anzeigen", choices=SHOW_CHOICES)

FUNCTIONS = (
    BranchFunction(
        key="waehrung",
        title="Währungsumrechnung",
        description="Betrag mit aktuellem Wechselkurs umrechnen",
        help_text=(
            "Der aktuelle Referenzkurs der Europäischen Zentralbank wird über eine "
            "kostenfreie Schnittstelle abgerufen (Internet nötig, höchstens 5 s). "
            "Zielbetrag gleich Betrag mal Wechselkurs, auf zwei Nachkommastellen gerundet. "
            "Bei gleicher Quell- und Zielwährung ist der Kurs 1, dann wird nichts abgerufen. "
            "Zur Wahl stehen alle 30 Währungen, für die die EZB einen Referenzkurs führt."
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
        description="Aktueller Kurs mit Tagesentwicklung",
        help_text=(
            "Die Aktie wird über die Suche von Yahoo Finance gefunden: Name oder Kürzel "
            "eingeben (z. B. „Apple“ oder „SAP“) und einen Treffer wählen. Der aktuelle Kurs "
            "und der Schlusskurs des Vortags werden über eine kostenfreie Schnittstelle "
            "abgerufen (Internet nötig, höchstens 5 s). Die Tagesentwicklung in Prozent ist "
            "(aktueller Kurs geteilt durch Vortagesschluss minus 1) mal 100, gerechnet in der "
            "Handelswährung. „In Euro“ rechnet Kurs und Kursverlauf mit dem aktuellen "
            "Referenzkurs der EZB um; „in Handelswährung“ zeigt sie z. B. in US-Dollar. "
            "Zusätzlich wird der Kursverlauf der letzten drei Monate als Diagramm gezeigt."
        ),
        parameters=(AKTIE, ANZEIGE),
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
