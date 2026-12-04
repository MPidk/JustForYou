import json
from decimal import Decimal

import pytest

from branchenmodule import mod_finance
from branchenmodule.mod_finance import (
    CURRENCIES,
    SHOW_EURO,
    StockQuote,
    exchange_rate,
    search_stocks,
    stock_history,
    stock_quote,
)
from grundrechner.mod_calcbase import CalculationError, SearchHit, encode_code, to_decimal

IN_EURO = SHOW_EURO
IN_HANDELSWAEHRUNG = 1 - SHOW_EURO
ZWEI_TAGE = [1786345200, 1786431600]


class Response:
    def __init__(self, payload):
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.payload


def fake_network(monkeypatch, **antworten):
    aufrufe = []

    def urlopen(request, timeout):
        url = request if isinstance(request, str) else request.full_url
        aufrufe.append((url, timeout))
        for teil_der_url, antwort in antworten.items():
            if teil_der_url in url:
                if isinstance(antwort, Exception):
                    raise antwort
                return Response(antwort)
        raise AssertionError(url)

    monkeypatch.setattr(mod_finance, "urlopen", urlopen)
    return aufrufe


def meta(**werte):
    return {"chart": {"result": [{"meta": werte}]}}


def verlauf(zeitpunkte, schlusskurse, **werte):
    ergebnis = {"timestamp": zeitpunkte, "indicators": {"quote": [{"close": schlusskurse}]}}
    if werte:
        ergebnis["meta"] = werte
    return {"chart": {"result": [ergebnis]}}


HISTORY = verlauf([1786345200, 1786431600, 1786518000], [179.5, None, 181.25])
SAP = meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR", longName="SAP SE")


def rechne(key, *werte):
    funktion = mod_finance.branch_module().function(key)
    return funktion.run([to_decimal(wert) for wert in werte])


def umrechnen(von, nach, betrag):
    return rechne("waehrung", CURRENCIES.index(von), CURRENCIES.index(nach), betrag)


def aktienkurs(kuerzel, anzeige=IN_EURO):
    return rechne("aktienkurs", encode_code(kuerzel), anzeige)


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def kurse(ergebnis):
    return [kurs for _tag, kurs in ergebnis.series.points]


def us_aktie(monkeypatch):
    fake_network(
        monkeypatch,
        frankfurter={"rates": {"EUR": 0.9}},
        **{
            "range=1d": meta(regularMarketPrice=200, chartPreviousClose=160, currency="USD"),
            "range=3mo": verlauf(ZWEI_TAGE, [100, 110], currency="USD"),
        },
    )


def test_exchange_rate_should_return_one_for_same_currency_without_network(monkeypatch):
    fake_network(monkeypatch)
    assert exchange_rate("EUR", "EUR") == 1


def test_exchange_rate_should_read_ecb_rate_exactly(monkeypatch):
    fake_network(monkeypatch, frankfurter=b'{"rates": {"USD": 1.1165}}')
    assert exchange_rate("EUR", "USD") == Decimal("1.1165")


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param(TimeoutError(), id="Zeitüberschreitung"),
        pytest.param({"rates": {}}, id="ohne Kurs"),
    ],
)
def test_exchange_rate_throws_calculation_error_when_rate_not_available(monkeypatch, antwort):
    fake_network(monkeypatch, frankfurter=antwort)
    with pytest.raises(CalculationError, match="Wechselkurs"):
        exchange_rate("EUR", "USD")


def test_exchange_rate_throws_calculation_error_when_time_is_up(monkeypatch):
    fake_network(monkeypatch)
    with pytest.raises(CalculationError, match="Zeitüberschreitung nach 5 s"):
        exchange_rate("EUR", "USD", timeout=0)


SUCHE = {
    "quotes": [
        {"symbol": "AAPL", "longname": "Apple  Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "SAAPL=F", "shortname": "Apple Futures", "quoteType": "FUTURE"},
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "lower.x", "longname": "Kleinbuchstaben", "quoteType": "EQUITY"},
        {"symbol": "APC.F", "shortname": "Apple", "exchange": "FRA", "quoteType": "EQUITY"},
        {"symbol": "NONAME", "quoteType": "EQUITY"},
        "kein Eintrag",
    ]
}


def test_search_stocks_should_return_each_stock_once_with_name_symbol_and_exchange(monkeypatch):
    fake_network(monkeypatch, **{"finance/search": SUCHE})
    assert search_stocks(" Apple ") == (
        SearchHit("AAPL", "Apple Inc. · AAPL · NASDAQ"),
        SearchHit("APC.F", "Apple · APC.F · FRA"),
        SearchHit("NONAME", "NONAME"),
    )


@pytest.mark.parametrize("antwort", [OSError("offline"), {"quotes": "x"}])
def test_search_stocks_throws_calculation_error_when_search_fails(monkeypatch, antwort):
    fake_network(monkeypatch, **{"finance/search": antwort})
    with pytest.raises(CalculationError, match="Aktiensuche"):
        search_stocks("Apple")


def test_stock_quote_should_convert_pence_into_pounds(monkeypatch):
    kurs = meta(
        regularMarketPrice=12345, chartPreviousClose=12000, currency="GBp", shortName="Shell  plc"
    )
    fake_network(monkeypatch, **{"range=1d": kurs})
    erwartet = StockQuote(Decimal("123.45"), Decimal("120"), "GBP", "Shell plc")
    assert stock_quote("SHEL.L") == erwartet


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param({"chart": {"result": []}}, id="kein Ergebnis"),
        pytest.param(
            meta(regularMarketPrice=1, chartPreviousClose=0, currency="EUR"), id="Vortag 0"
        ),
    ],
)
def test_stock_quote_throws_calculation_error_when_quote_unusable(monkeypatch, antwort):
    fake_network(monkeypatch, **{"range=1d": antwort})
    with pytest.raises(CalculationError):
        stock_quote("SAP.DE")


def test_stock_history_should_skip_days_without_closing_price(monkeypatch):
    fake_network(monkeypatch, **{"range=3mo": HISTORY})
    assert [kurs for _tag, kurs in stock_history("SAP.DE")] == [Decimal("179.5"), Decimal("181.25")]


def test_stock_history_throws_calculation_error_when_only_one_day(monkeypatch):
    fake_network(monkeypatch, **{"range=3mo": verlauf([1786345200], [1])})
    with pytest.raises(CalculationError, match="kein Kursverlauf"):
        stock_history("SAP.DE")


class FinanceModuleTest:
    def test_waehrung_should_convert_amount_with_ecb_rate(self, monkeypatch):
        fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
        ergebnis = umrechnen("EUR", "USD", 100)
        assert ergebnis.result == "111,65 USD (Kurs 1 EUR = 1,1165 USD)"
        assert einzelwerte(ergebnis) == {
            "Zielbetrag": Decimal("111.65"),
            "Wechselkurs": Decimal("1.1165"),
        }

    def test_aktienkurs_should_return_price_daily_change_and_history_in_euro(self, monkeypatch):
        fake_network(monkeypatch, **{"range=1d": SAP, "range=3mo": HISTORY})
        ergebnis = aktienkurs("SAP.DE")
        assert ergebnis.result == "Kurs 210,75 €; Tagesentwicklung -2,32 %"
        assert einzelwerte(ergebnis) == {
            "Kurs": Decimal("210.75"),
            "Tagesentwicklung": Decimal("-2.32"),
        }
        assert kurse(ergebnis) == [Decimal("179.5"), Decimal("181.25")]

    def test_aktienkurs_should_convert_us_stock_into_euro_with_rate(self, monkeypatch):
        us_aktie(monkeypatch)
        ergebnis = aktienkurs("AAPL")
        assert ergebnis.result == "Kurs 180,00 €; Tagesentwicklung +25,00 %"
        assert einzelwerte(ergebnis) == {
            "Kurs": 180,
            "Tagesentwicklung": 25,
            "Wechselkurs": Decimal("0.9"),
        }
        assert kurse(ergebnis) == [90, 99]

    def test_aktienkurs_should_keep_trading_currency_when_chosen(self, monkeypatch):
        us_aktie(monkeypatch)
        ergebnis = aktienkurs("AAPL", IN_HANDELSWAEHRUNG)
        assert ergebnis.result == "Kurs 200,00 USD; Tagesentwicklung +25,00 %"
        assert kurse(ergebnis) == [100, 110]

    def test_aktienkurs_should_work_without_history(self, monkeypatch):
        kurs = meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR")
        fake_network(monkeypatch, **{"range=1d": kurs, "range=3mo": TimeoutError()})
        ergebnis = aktienkurs("SAP.DE")
        assert ergebnis.value == 110
        assert ergebnis.series is None

    def test_aktienkurs_throws_calculation_error_when_ecb_has_no_rate(self, monkeypatch):
        kurs = meta(regularMarketPrice=600, chartPreviousClose=590, currency="TWD")
        fake_network(monkeypatch, **{"range=1d": kurs})
        with pytest.raises(CalculationError, match="in Handelswährung"):
            aktienkurs("2330.TW")

    def test_aktienkurs_should_wait_at_most_5_seconds_in_total(self, monkeypatch):
        aufrufe = fake_network(monkeypatch, **{"range=1d": SAP, "range=3mo": HISTORY})
        aktienkurs("SAP.DE")
        assert all(0 < timeout <= 5 for _url, timeout in aufrufe)
