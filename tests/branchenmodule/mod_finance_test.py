import io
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
ERSTER_TAG = 1786345200
EIN_TAG = 86400
ADRESSE = {
    "wechselkurs": "api.frankfurter.dev",
    "suche": "finance/search",
    "kurs": "range=1d",
    "verlauf": "range=3mo",
}


def netz(monkeypatch, **antworten):
    wartezeiten = []

    def urlopen(anfrage, timeout):
        url = anfrage if isinstance(anfrage, str) else anfrage.full_url
        wartezeiten.append(timeout)
        for name, antwort in antworten.items():
            if ADRESSE[name] in url:
                if isinstance(antwort, Exception):
                    raise antwort
                return io.BytesIO(json.dumps(antwort).encode())
        raise AssertionError(f"Unerwarteter Netzzugriff: {url}")

    monkeypatch.setattr(mod_finance, "urlopen", urlopen)
    return wartezeiten


def wechselkurs_antwort(waehrung, kurs):
    return {"rates": {waehrung: kurs}}


def kurs_antwort(preis, vortag, waehrung, name=""):
    meta = {
        "regularMarketPrice": preis,
        "chartPreviousClose": vortag,
        "currency": waehrung,
        "longName": name,
    }
    return {"chart": {"result": [{"meta": meta}]}}


def verlauf_antwort(*schlusskurse, waehrung="EUR"):
    tage = [ERSTER_TAG + nummer * EIN_TAG for nummer in range(len(schlusskurse))]
    verlauf = {
        "meta": {"currency": waehrung},
        "timestamp": tage,
        "indicators": {"quote": [{"close": list(schlusskurse)}]},
    }
    return {"chart": {"result": [verlauf]}}


def treffer(symbol, art="EQUITY", name="", boerse=""):
    return {"symbol": symbol, "quoteType": art, "longname": name, "exchDisp": boerse}


def such_antwort(*eintraege):
    return {"quotes": list(eintraege)}


def us_aktie(monkeypatch):
    netz(
        monkeypatch,
        kurs=kurs_antwort(preis=200, vortag=160, waehrung="USD"),
        verlauf=verlauf_antwort(100, 110, waehrung="USD"),
        wechselkurs=wechselkurs_antwort("EUR", 0.9),
    )


def rechne(key, *werte):
    return mod_finance.branch_module().function(key).run([to_decimal(wert) for wert in werte])


def umrechnen(von, nach, betrag):
    return rechne("waehrung", CURRENCIES.index(von), CURRENCIES.index(nach), betrag)


def aktienkurs(kuerzel, anzeige=IN_EURO):
    return rechne("aktienkurs", encode_code(kuerzel), anzeige)


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def schlusskurse(ergebnis):
    return [schlusskurs for _tag, schlusskurs in ergebnis.series.points]


def test_exchange_rate_should_return_one_for_same_currency_without_network(monkeypatch):
    netz(monkeypatch)

    assert exchange_rate("EUR", "EUR") == 1


def test_exchange_rate_should_return_ecb_rate(monkeypatch):
    netz(monkeypatch, wechselkurs=wechselkurs_antwort("USD", 1.1165))

    assert exchange_rate("EUR", "USD") == Decimal("1.1165")


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param(TimeoutError(), id="Zeitüberschreitung"),
        pytest.param({"rates": {}}, id="ohne Kurs"),
    ],
)
def test_exchange_rate_throws_calculation_error_when_rate_not_available(monkeypatch, antwort):
    netz(monkeypatch, wechselkurs=antwort)

    with pytest.raises(CalculationError, match="Wechselkurs"):
        exchange_rate("EUR", "USD")


def test_exchange_rate_throws_calculation_error_when_time_is_up(monkeypatch):
    netz(monkeypatch)

    with pytest.raises(CalculationError, match="Zeitüberschreitung nach 5 s"):
        exchange_rate("EUR", "USD", timeout=0)


def test_search_stocks_should_list_each_stock_once_and_skip_other_hits(monkeypatch):
    apple = treffer("AAPL", name="Apple Inc.", boerse="NASDAQ")
    future = treffer("SAAPL=F", art="FUTURE")
    kleinbuchstaben = treffer("lower.x")
    netz(monkeypatch, suche=such_antwort(apple, future, apple, kleinbuchstaben))

    assert search_stocks("Apple") == (SearchHit("AAPL", "Apple Inc. · AAPL · NASDAQ"),)


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param(OSError("offline"), id="offline"),
        pytest.param({"quotes": "x"}, id="ungültige Antwort"),
    ],
)
def test_search_stocks_throws_calculation_error_when_search_fails(monkeypatch, antwort):
    netz(monkeypatch, suche=antwort)

    with pytest.raises(CalculationError, match="Aktiensuche"):
        search_stocks("Apple")


def test_stock_quote_should_convert_pence_into_pounds(monkeypatch):
    netz(monkeypatch, kurs=kurs_antwort(preis=12345, vortag=12000, waehrung="GBp", name="Shell"))

    erwartet = StockQuote(Decimal("123.45"), Decimal("120"), "GBP", "Shell")
    assert stock_quote("SHEL.L") == erwartet


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param({"chart": {"result": []}}, id="kein Ergebnis"),
        pytest.param(kurs_antwort(preis=1, vortag=0, waehrung="EUR"), id="Vortag 0"),
    ],
)
def test_stock_quote_throws_calculation_error_when_quote_unusable(monkeypatch, antwort):
    netz(monkeypatch, kurs=antwort)

    with pytest.raises(CalculationError, match="kein Kurs"):
        stock_quote("SAP.DE")


def test_stock_history_should_skip_days_without_closing_price(monkeypatch):
    netz(monkeypatch, verlauf=verlauf_antwort(179.5, None, 181.25))

    verlauf = stock_history("SAP.DE")

    assert [schlusskurs for _tag, schlusskurs in verlauf] == [Decimal("179.5"), Decimal("181.25")]


def test_stock_history_throws_calculation_error_when_only_one_day(monkeypatch):
    netz(monkeypatch, verlauf=verlauf_antwort(179.5))

    with pytest.raises(CalculationError, match="kein Kursverlauf"):
        stock_history("SAP.DE")


class FinanceModuleTest:
    def test_waehrung_should_convert_amount_with_ecb_rate(self, monkeypatch):
        netz(monkeypatch, wechselkurs=wechselkurs_antwort("USD", 1.1165))

        ergebnis = umrechnen(von="EUR", nach="USD", betrag=100)

        assert einzelwerte(ergebnis) == {
            "Zielbetrag": Decimal("111.65"),
            "Wechselkurs": Decimal("1.1165"),
        }

    def test_aktienkurs_should_return_price_daily_change_and_history_in_euro(self, monkeypatch):
        netz(
            monkeypatch,
            kurs=kurs_antwort(preis=210.75, vortag=215.75, waehrung="EUR"),
            verlauf=verlauf_antwort(179.5, 181.25),
        )

        ergebnis = aktienkurs("SAP.DE")

        assert einzelwerte(ergebnis) == {
            "Kurs": Decimal("210.75"),
            "Tagesentwicklung": Decimal("-2.32"),
        }
        assert schlusskurse(ergebnis) == [Decimal("179.5"), Decimal("181.25")]

    def test_aktienkurs_should_convert_us_stock_into_euro_with_rate(self, monkeypatch):
        us_aktie(monkeypatch)

        ergebnis = aktienkurs("AAPL")

        assert einzelwerte(ergebnis) == {
            "Kurs": 180,
            "Tagesentwicklung": 25,
            "Wechselkurs": Decimal("0.9"),
        }
        assert schlusskurse(ergebnis) == [90, 99]

    def test_aktienkurs_should_keep_trading_currency_when_chosen(self, monkeypatch):
        us_aktie(monkeypatch)

        ergebnis = aktienkurs("AAPL", IN_HANDELSWAEHRUNG)

        assert einzelwerte(ergebnis) == {"Kurs": 200, "Tagesentwicklung": 25}
        assert schlusskurse(ergebnis) == [100, 110]

    def test_aktienkurs_should_work_without_history(self, monkeypatch):
        netz(
            monkeypatch,
            kurs=kurs_antwort(preis=110, vortag=100, waehrung="EUR"),
            verlauf=TimeoutError(),
        )

        ergebnis = aktienkurs("SAP.DE")

        assert ergebnis.value == 110
        assert ergebnis.series is None

    def test_aktienkurs_throws_calculation_error_when_ecb_has_no_rate(self, monkeypatch):
        netz(monkeypatch, kurs=kurs_antwort(preis=600, vortag=590, waehrung="TWD"))

        with pytest.raises(CalculationError, match="in Handelswährung"):
            aktienkurs("2330.TW")

    def test_aktienkurs_should_wait_at_most_5_seconds_in_total(self, monkeypatch):
        wartezeiten = netz(
            monkeypatch,
            kurs=kurs_antwort(preis=210.75, vortag=215.75, waehrung="EUR"),
            verlauf=verlauf_antwort(179.5, 181.25),
        )

        aktienkurs("SAP.DE")

        assert all(0 < wartezeit <= 5 for wartezeit in wartezeiten)
