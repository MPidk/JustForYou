"""Finanzrechner: Währungsumrechnung und Aktienkurs (/F700/, /F710/, /L100/), ohne echtes Netz."""

from decimal import Decimal

import pytest

from branchenmodule import mod_finance
from branchenmodule.mod_finance import CURRENCIES, SHOW_EURO, search_stocks, stock_history
from grundrechner.mod_calcbase import CalculationError, SearchHit, ValidationError, encode_code
from tests.branchenmodule.finanz_netz import HISTORY, fake_network, history_payload, meta
from tests.branchenmodule.hilfen import einzelwerte, rechne

IN_EURO = SHOW_EURO
IN_HANDELSWAEHRUNG = 1 - SHOW_EURO
ZWEI_TAGE = [1786345200, 1786431600]


def umrechnen(von, nach, betrag):
    return rechne(mod_finance, "waehrung", CURRENCIES.index(von), CURRENCIES.index(nach), betrag)


def aktienkurs(kuerzel, anzeige=IN_EURO):
    return rechne(mod_finance, "aktienkurs", encode_code(kuerzel), anzeige)


def test_alle_30_waehrungen_der_ezb():
    assert len(set(CURRENCIES)) == 30
    assert CURRENCIES[0] == "EUR"


def test_waehrungsumrechnung(monkeypatch):
    fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
    ergebnis = umrechnen("EUR", "USD", 100)
    assert ergebnis.value == Decimal("111.65")
    assert ergebnis.result == "111,65 USD (Kurs 1 EUR = 1,1165 USD)"


def test_gleiche_waehrung_braucht_kein_netz(monkeypatch):
    fake_network(monkeypatch)
    assert umrechnen("EUR", "EUR", 100).result == "100,00 EUR"


def test_l100_abfrage_wartet_hoechstens_5_sekunden(monkeypatch):
    aufrufe = fake_network(monkeypatch, frankfurter={"rates": {"USD": 1}})
    umrechnen("EUR", "USD", 1)
    assert aufrufe[0][1] == 5


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param(TimeoutError(), id="Zeitüberschreitung"),
        pytest.param(OSError("offline"), id="offline"),
        pytest.param(b"kein json", id="kaputte Antwort"),
        pytest.param({"rates": {}}, id="ohne Kurs"),
    ],
)
def test_l100_wechselkurs_nicht_abrufbar(monkeypatch, antwort):
    fake_network(monkeypatch, frankfurter=antwort)
    with pytest.raises(CalculationError):
        umrechnen("EUR", "USD", 100)


def test_aktienkurs_in_euro_mit_tagesentwicklung_und_verlauf(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR"),
            "range=3mo": HISTORY,
        },
    )
    ergebnis = aktienkurs("SAP.DE")
    assert einzelwerte(ergebnis) == {
        "Kurs": Decimal("210.75"),
        "Tagesentwicklung": Decimal("-2.32"),
    }
    assert [kurs for _tag, kurs in ergebnis.series.points] == [Decimal("179.5"), Decimal("181.25")]


def us_aktie(monkeypatch):
    fake_network(
        monkeypatch,
        frankfurter={"rates": {"EUR": 0.9}},
        **{
            "range=1d": meta(regularMarketPrice=200, chartPreviousClose=160, currency="USD"),
            "range=3mo": history_payload(ZWEI_TAGE, [100, 110], currency="USD"),
        },
    )


def test_us_aktie_wird_in_euro_umgerechnet(monkeypatch):
    us_aktie(monkeypatch)
    ergebnis = aktienkurs("AAPL")
    assert einzelwerte(ergebnis) == {
        "Kurs": 180,
        "Tagesentwicklung": 25,
        "Wechselkurs": Decimal("0.9"),
    }
    assert [kurs for _tag, kurs in ergebnis.series.points] == [90, 99]


def test_us_aktie_in_handelswaehrung(monkeypatch):
    us_aktie(monkeypatch)
    ergebnis = aktienkurs("AAPL", IN_HANDELSWAEHRUNG)
    assert ergebnis.result == "Kurs 200,00 USD; Tagesentwicklung +25,00 %"


def test_pence_werden_in_pfund_angezeigt(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=12345, chartPreviousClose=12000, currency="GBp"),
            "range=3mo": history_payload(ZWEI_TAGE, [12000, 12345], currency="GBp"),
        },
    )
    assert aktienkurs("SHEL.L", IN_HANDELSWAEHRUNG).value == Decimal("123.45")


def test_ohne_ezb_kurs_hilft_nur_die_handelswaehrung(monkeypatch):
    fake_network(
        monkeypatch,
        **{"range=1d": meta(regularMarketPrice=600, chartPreviousClose=590, currency="TWD")},
    )
    with pytest.raises(CalculationError, match="in Handelswährung"):
        aktienkurs("2330.TW")


def test_kurs_auch_ohne_kursverlauf(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR"),
            "range=3mo": TimeoutError(),
        },
    )
    ergebnis = aktienkurs("SAP.DE")
    assert ergebnis.value == 110
    assert ergebnis.series is None


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param({"chart": {"result": []}}, id="kein Ergebnis"),
        pytest.param(meta(regularMarketPrice=1, chartPreviousClose=1), id="ohne Währung"),
        pytest.param(
            meta(regularMarketPrice=1, chartPreviousClose=0, currency="EUR"), id="Vortag 0"
        ),
        pytest.param(
            meta(regularMarketPrice="x", chartPreviousClose=1, currency="EUR"), id="kein Kurs"
        ),
        pytest.param(TimeoutError(), id="Zeitüberschreitung"),
    ],
)
def test_unbrauchbarer_kurs(monkeypatch, antwort):
    fake_network(monkeypatch, **{"range=1d": antwort, "range=3mo": HISTORY})
    with pytest.raises(CalculationError):
        aktienkurs("SAP.DE")


@pytest.mark.parametrize(
    "antwort",
    [
        pytest.param({"chart": {"result": [{}]}}, id="leer"),
        pytest.param({"chart": {"result": ["kein Objekt"]}}, id="kaputt"),
        pytest.param(history_payload([1786345200], [1]), id="nur ein Tag"),
    ],
)
def test_unbrauchbarer_kursverlauf(monkeypatch, antwort):
    fake_network(monkeypatch, **{"range=3mo": antwort})
    with pytest.raises(CalculationError):
        stock_history("SAP.DE")


def test_l100_kursverlauf_nach_ablauf_der_zeit(monkeypatch):
    fake_network(monkeypatch)
    with pytest.raises(CalculationError, match="Zeitüberschreitung"):
        stock_history("SAP.DE", 0)


def test_aktie_braucht_ein_gueltiges_kuerzel():
    with pytest.raises(ValidationError):
        rechne(mod_finance, "aktienkurs", Decimal("0.5"), IN_EURO)


SUCHE = {
    "quotes": [
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "SAAPL=F", "shortname": "Apple Futures", "quoteType": "FUTURE"},
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
        {"symbol": "lower.x", "longname": "Kleinbuchstaben", "quoteType": "EQUITY"},
        {"symbol": "NONAME", "quoteType": "EQUITY"},
        "kein Eintrag",
    ]
}


def test_suche_liefert_jede_aktie_einmal(monkeypatch):
    fake_network(monkeypatch, **{"finance/search": SUCHE})
    assert search_stocks(" Apple ") == (
        SearchHit("AAPL", "Apple Inc. · AAPL · NASDAQ"),
        SearchHit("NONAME", "NONAME"),
    )


def test_leere_suche_braucht_kein_netz(monkeypatch):
    fake_network(monkeypatch)
    assert search_stocks("   ") == ()


@pytest.mark.parametrize(
    "antwort", [OSError("offline"), TimeoutError(), b"kein json", {"quotes": "x"}, ["x"]]
)
def test_suche_fehlgeschlagen(monkeypatch, antwort):
    fake_network(monkeypatch, **{"finance/search": antwort})
    with pytest.raises(CalculationError, match="Aktiensuche"):
        search_stocks("Apple")


def test_kuerzel_mit_sonderzeichen_wird_in_der_adresse_maskiert(monkeypatch):
    aufrufe = fake_network(monkeypatch, **{"range=1d": TimeoutError()})
    with pytest.raises(CalculationError):
        aktienkurs("^GDAXI")
    assert "/chart/%5EGDAXI?" in aufrufe[0][0]
