"""Finanzrechner: alle EZB-Währungen, Aktiensuche, Kurse in Euro oder Handelswährung."""

from datetime import date
from decimal import Decimal

import pytest
from finanz_netz import HISTORY, fake_network, history_payload, meta

from branchenmodule import mod_finance
from grundrechner.mod_calcbase import (
    CODE_MAX_LENGTH,
    CalculationError,
    ParameterDef,
    SearchHit,
    ValidationError,
    decode_code,
    encode_code,
)

EURO = mod_finance.SHOW_EURO
ORIGINAL = 1 - mod_finance.SHOW_EURO


def run(key, values):
    function = mod_finance.branch_module().function(key)
    return function.run([Decimal(value) for value in values])


def parameter(key, index, values=()):
    function = mod_finance.branch_module().function(key)
    return function.parameter(index, [Decimal(value) for value in values])


def items(result):
    return [(item.label, item.text, item.value) for item in result.items]


def currency(code):
    return mod_finance.CURRENCIES.index(code)


def stock(symbol, show=EURO):
    return [encode_code(symbol), show]


# Währungen


def test_all_30_ecb_currencies_with_names():
    assert len(mod_finance.CURRENCIES) == 30
    assert len(set(mod_finance.CURRENCIES)) == 30
    assert mod_finance.CURRENCIES[:3] == ("EUR", "USD", "GBP")
    for code in ("IDR", "ILS", "ISK", "MYR", "PHP", "THB"):
        assert code in mod_finance.CURRENCIES
    labels = parameter("waehrung", 0).choices
    assert labels == mod_finance.CURRENCY_LABELS
    assert labels[currency("USD")] == "USD · US-Dollar"
    pairs = zip(labels, mod_finance.CURRENCIES, strict=True)
    assert all(label.startswith(code) for label, code in pairs)


def test_currency_conversion(monkeypatch):
    calls = fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
    result = run("waehrung", [currency("EUR"), currency("USD"), 100])
    assert result.value == Decimal("111.65")
    assert result.result == "111,65 USD (Kurs 1 EUR = 1,1165 USD)"
    assert result.task == "Währung: 100,00 EUR in USD"
    assert calls[0][1] == 5


def test_new_currency_is_converted(monkeypatch):
    calls = fake_network(monkeypatch, frankfurter={"rates": {"THB": 38.5}})
    result = run("waehrung", [currency("EUR"), currency("THB"), 10])
    assert result.result == "385,00 THB (Kurs 1 EUR = 38,5 THB)"
    assert "from=EUR&to=THB" in calls[0][0]


def test_currency_amount_unit_follows_source():
    amount = parameter("waehrung", 2, [currency("USD"), currency("EUR")])
    assert amount.unit == "USD"
    assert amount.allows_negative is False


def test_currency_items(monkeypatch):
    fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
    result = run("waehrung", [currency("EUR"), currency("USD"), 100])
    assert items(result) == [
        ("Zielbetrag", "111,65 USD", Decimal("111.65")),
        ("Wechselkurs", "1 EUR = 1,1165 USD", Decimal("1.1165")),
    ]
    same = run("waehrung", [currency("EUR"), currency("EUR"), 100])
    assert items(same) == [("Zielbetrag", "100,00 EUR", 100), ("Wechselkurs", "1 EUR = 1 EUR", 1)]


@pytest.mark.parametrize(
    "payload", [TimeoutError(), OSError("offline"), b"kein json", {"rates": {}}]
)
def test_l100_currency_errors(monkeypatch, payload):
    fake_network(monkeypatch, frankfurter=payload)
    with pytest.raises(CalculationError):
        run("waehrung", [currency("EUR"), currency("USD"), 100])


# Kürzel im Modulvertrag


@pytest.mark.parametrize(
    "code", ["AAPL", "SAP.DE", "BRK-B", "^GDAXI", "EURUSD=X", "0700.HK", "Z" * CODE_MAX_LENGTH]
)
def test_codes_survive_the_decimal_contract(code):
    value = encode_code(code)
    assert value == value.to_integral_value() and value > 0
    assert len(str(value)) <= 26
    assert decode_code(value) == code


@pytest.mark.parametrize("code", ["", "aapl", "A B", "Z" * (CODE_MAX_LENGTH + 1), "ÄPFEL"])
def test_invalid_codes_are_rejected(code):
    with pytest.raises(ValidationError):
        encode_code(code)


@pytest.mark.parametrize(
    "value", ["0", "-1", "1.5", "41", "Infinity", str(41**17)]
)
def test_invalid_code_values_are_rejected(value):
    with pytest.raises(ValidationError):
        decode_code(Decimal(value))


def test_search_parameter_is_a_choice():
    definition = ParameterDef("Aktie", search=lambda _text, _timeout: ())
    assert definition.is_choice
    assert not definition.allows_negative
    assert not definition.allows_decimal
    assert definition.range_text() == "ein Treffer der Suche"
    definition.check(encode_code("AAPL"))
    with pytest.raises(ValidationError, match="Treffer der Suche"):
        definition.check(Decimal("1.5"))
    assert parameter("aktienkurs", 0).search is mod_finance.search_stocks
    assert parameter("aktienkurs", 1).choices == ("in Euro", "in Handelswährung")


def test_stock_function_rejects_values_that_are_no_code():
    with pytest.raises(ValidationError):
        run("aktienkurs", [Decimal("0.5"), EURO])


# Aktiensuche

SEARCH = {
    "quotes": [
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "SAAPL=F", "shortname": "Apple Futures", "quoteType": "FUTURE"},
        {"symbol": "APC.DE", "shortname": "Apple Inc.    R", "exchange": "GER",
         "quoteType": "EQUITY"},
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "lower.x", "longname": "Kleinbuchstaben", "quoteType": "EQUITY"},
        {"symbol": "NONAME", "quoteType": "EQUITY"},
        "kein Eintrag",
    ]
}


def test_search_finds_only_stocks(monkeypatch):
    calls = fake_network(monkeypatch, **{"finance/search": SEARCH})
    hits = mod_finance.search_stocks(" Apple Inc ")
    assert hits == (
        SearchHit("AAPL", "Apple Inc. · AAPL · NASDAQ"),
        SearchHit("APC.DE", "Apple Inc. R · APC.DE · GER"),
        SearchHit("NONAME", "NONAME"),
    )
    url, timeout = calls[0]
    assert "q=Apple+Inc&" in url
    assert "newsCount=0" in url
    assert timeout == 5


def test_empty_search_needs_no_network(monkeypatch):
    fake_network(monkeypatch)
    assert mod_finance.search_stocks("   ") == ()


@pytest.mark.parametrize(
    "payload", [OSError("offline"), TimeoutError(), b"kein json", {"quotes": "x"}, ["x"]]
)
def test_search_errors(monkeypatch, payload):
    fake_network(monkeypatch, **{"finance/search": payload})
    with pytest.raises(CalculationError, match="Aktiensuche"):
        mod_finance.search_stocks("Apple")


# Aktienkurs


def test_stock_quote_in_euro_with_history(monkeypatch):
    calls = fake_network(
        monkeypatch,
        **{
            "range=1d": meta(
                regularMarketPrice=210.75,
                chartPreviousClose=215.75,
                currency="EUR",
                longName="SAP SE",
            ),
            "range=3mo": HISTORY,
        },
    )
    result = run("aktienkurs", stock("SAP.DE"))
    assert result.value == Decimal("210.75")
    assert result.result == "Kurs 210,75 €; Tagesentwicklung -2,32 %"
    assert result.task == "Aktienkurs: SAP SE (SAP.DE)"
    assert result.series is not None
    assert result.series.title == "SAP.DE · Schlusskurs in €, letzte 3 Monate"
    assert result.series.unit == "€"
    points = result.series.points
    assert [price for _day, price in points] == [Decimal("179.5"), Decimal("181.25")]
    assert all(isinstance(day, date) for day, _price in points)
    assert all("frankfurter" not in url for url, _timeout in calls)


def test_us_stock_converted_to_euro(monkeypatch):
    calls = fake_network(
        monkeypatch,
        frankfurter={"rates": {"EUR": 0.9}},
        **{
            "range=1d": meta(
                regularMarketPrice=200, chartPreviousClose=160, currency="USD", shortName="Apple"
            ),
            "range=3mo": history_payload([1786345200, 1786431600], [100, 110], currency="USD"),
        },
    )
    result = run("aktienkurs", stock("AAPL"))
    assert result.task == "Aktienkurs: Apple (AAPL)"
    assert result.result == "Kurs 180,00 €; Tagesentwicklung +25,00 %"
    assert items(result) == [
        ("Kurs", "180,00 €", 180),
        ("Tagesentwicklung", "+25,00 %", 25),
        ("Wechselkurs", "1 USD = 0,9 EUR", Decimal("0.9")),
    ]
    assert result.series.unit == "€"
    assert [price for _day, price in result.series.points] == [90, 99]
    assert any("from=USD&to=EUR" in url for url, _timeout in calls)


def test_us_stock_in_trading_currency_needs_no_exchange_rate(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=200, chartPreviousClose=160, currency="USD"),
            "range=3mo": history_payload([1786345200, 1786431600], [100, 110], currency="USD"),
        },
    )
    result = run("aktienkurs", stock("AAPL", ORIGINAL))
    assert result.task == "Aktienkurs: AAPL"
    assert result.result == "Kurs 200,00 USD; Tagesentwicklung +25,00 %"
    assert [label for label, _text, _value in items(result)] == ["Kurs", "Tagesentwicklung"]
    assert result.series.title == "AAPL · Schlusskurs in USD, letzte 3 Monate"
    assert result.series.unit == "USD"


def test_pence_are_shown_as_pounds(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=12345, chartPreviousClose=12000, currency="GBp"),
            "range=3mo": history_payload([1786345200, 1786431600], [12000, 12345], currency="GBp"),
        },
    )
    result = run("aktienkurs", stock("SHEL.L", ORIGINAL))
    assert result.result == "Kurs 123,45 GBP; Tagesentwicklung +2,88 %"
    assert [price for _day, price in result.series.points] == [120, Decimal("123.45")]


def test_currency_without_ecb_rate_suggests_trading_currency(monkeypatch):
    fake_network(
        monkeypatch,
        **{"range=1d": meta(regularMarketPrice=600, chartPreviousClose=590, currency="TWD")},
    )
    with pytest.raises(CalculationError, match="in Handelswährung"):
        run("aktienkurs", stock("2330.TW"))


def test_stock_quote_rising_without_history(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR"),
            "range=3mo": TimeoutError(),
        },
    )
    result = run("aktienkurs", stock("SAP.DE"))
    assert result.result == "Kurs 110,00 €; Tagesentwicklung +10,00 %"
    assert result.series is None
    assert items(result) == [("Kurs", "110,00 €", 110), ("Tagesentwicklung", "+10,00 %", 10)]


@pytest.mark.parametrize(
    "payload",
    [
        {"chart": {"result": []}},
        {"chart": {"result": [{}]}},
        meta(regularMarketPrice=1, chartPreviousClose=1),
        meta(regularMarketPrice=1, chartPreviousClose=0, currency="EUR"),
        meta(regularMarketPrice="x", chartPreviousClose=1, currency="EUR"),
        TimeoutError(),
        b"kein json",
    ],
)
def test_stock_quote_unusable(monkeypatch, payload):
    fake_network(monkeypatch, **{"range=1d": payload, "range=3mo": HISTORY})
    with pytest.raises(CalculationError):
        run("aktienkurs", stock("SAP.DE"))


@pytest.mark.parametrize(
    "payload",
    [
        {"chart": {"result": []}},
        {"chart": {"result": [{}]}},
        {"chart": {"result": ["kein Objekt"]}},
        history_payload([1786345200], [1]),
    ],
)
def test_stock_history_unusable(monkeypatch, payload):
    fake_network(monkeypatch, **{"range=3mo": payload})
    with pytest.raises(CalculationError):
        mod_finance.stock_history("SAP.DE")


def test_stock_history_after_deadline(monkeypatch):
    fake_network(monkeypatch)
    with pytest.raises(CalculationError, match="Zeitüberschreitung"):
        mod_finance.stock_history("SAP.DE", 0)


def test_special_characters_in_symbols_are_escaped(monkeypatch):
    calls = fake_network(monkeypatch, **{"range=1d": TimeoutError()})
    with pytest.raises(CalculationError):
        run("aktienkurs", stock("^GDAXI"))
    assert "/chart/%5EGDAXI?" in calls[0][0]


def test_removed_finance_apis():
    assert not hasattr(mod_finance, "FinanceCalculator")
    assert not hasattr(mod_finance, "STOCKS")
