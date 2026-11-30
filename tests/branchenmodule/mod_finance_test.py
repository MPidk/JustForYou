"""Finanzrechner: Währungsumrechnung und Aktienkurs (/F700/, /F710/, /L100/), ohne echtes Netz."""

import json
from decimal import Decimal

import pytest

from branchenmodule import mod_finance
from branchenmodule.mod_finance import CURRENCIES, SHOW_EURO, search_stocks, stock_history
from grundrechner.mod_calcbase import (
    CalculationError,
    SearchHit,
    ValidationError,
    encode_code,
    to_decimal,
)


def rechne(key, *werte, modus=None):
    funktion = mod_finance.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


class Response:
    def __init__(self, payload):
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.payload


def fake_network(monkeypatch, **payloads):
    """Antwortet je nach Teil der URL (z. B. ``frankfurter``, ``range=1d``); sonst Fehler."""
    calls = []

    def urlopen(request, timeout):
        url = request if isinstance(request, str) else request.full_url
        calls.append((url, timeout))
        for marker, payload in payloads.items():
            if marker in url:
                if isinstance(payload, Exception):
                    raise payload
                return Response(payload)
        raise AssertionError(url)

    monkeypatch.setattr(mod_finance, "urlopen", urlopen)
    return calls


def meta(**values):
    return {"chart": {"result": [{"meta": values}]}}


def history_payload(stamps, closes, **values):
    result = {"timestamp": stamps, "indicators": {"quote": [{"close": closes}]}}
    if values:
        result["meta"] = values
    return {"chart": {"result": [result]}}


HISTORY = history_payload([1786345200, 1786431600, 1786518000], [179.5, None, 181.25])
IN_EURO = SHOW_EURO
IN_HANDELSWAEHRUNG = 1 - SHOW_EURO
ZWEI_TAGE = [1786345200, 1786431600]


def umrechnen(von, nach, betrag):
    return rechne("waehrung", CURRENCIES.index(von), CURRENCIES.index(nach), betrag)


def aktienkurs(kuerzel, anzeige=IN_EURO):
    return rechne("aktienkurs", encode_code(kuerzel), anzeige)


def test_alle_30_waehrungen_der_ezb():
    assert len(set(CURRENCIES)) == 30
    assert CURRENCIES[0] == "EUR"


def us_aktie(monkeypatch):
    fake_network(
        monkeypatch,
        frankfurter={"rates": {"EUR": 0.9}},
        **{
            "range=1d": meta(regularMarketPrice=200, chartPreviousClose=160, currency="USD"),
            "range=3mo": history_payload(ZWEI_TAGE, [100, 110], currency="USD"),
        },
    )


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


class FinanceModuleTest:
    def test_waehrungsumrechnung(self, monkeypatch):
        fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
        ergebnis = umrechnen("EUR", "USD", 100)
        assert ergebnis.value == Decimal("111.65")
        assert ergebnis.result == "111,65 USD (Kurs 1 EUR = 1,1165 USD)"

    def test_gleiche_waehrung_braucht_kein_netz(self, monkeypatch):
        fake_network(monkeypatch)
        assert umrechnen("EUR", "EUR", 100).result == "100,00 EUR"

    def test_l100_abfrage_wartet_hoechstens_5_sekunden(self, monkeypatch):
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
    def test_l100_wechselkurs_nicht_abrufbar(self, monkeypatch, antwort):
        fake_network(monkeypatch, frankfurter=antwort)
        with pytest.raises(CalculationError):
            umrechnen("EUR", "USD", 100)

    def test_aktienkurs_in_euro_mit_tagesentwicklung_und_verlauf(self, monkeypatch):
        fake_network(
            monkeypatch,
            **{
                "range=1d": meta(
                    regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR"
                ),
                "range=3mo": HISTORY,
            },
        )
        ergebnis = aktienkurs("SAP.DE")
        assert einzelwerte(ergebnis) == {
            "Kurs": Decimal("210.75"),
            "Tagesentwicklung": Decimal("-2.32"),
        }
        kurse = [kurs for _tag, kurs in ergebnis.series.points]
        assert kurse == [Decimal("179.5"), Decimal("181.25")]

    def test_us_aktie_wird_in_euro_umgerechnet(self, monkeypatch):
        us_aktie(monkeypatch)
        ergebnis = aktienkurs("AAPL")
        assert einzelwerte(ergebnis) == {
            "Kurs": 180,
            "Tagesentwicklung": 25,
            "Wechselkurs": Decimal("0.9"),
        }
        assert [kurs for _tag, kurs in ergebnis.series.points] == [90, 99]

    def test_us_aktie_in_handelswaehrung(self, monkeypatch):
        us_aktie(monkeypatch)
        ergebnis = aktienkurs("AAPL", IN_HANDELSWAEHRUNG)
        assert ergebnis.result == "Kurs 200,00 USD; Tagesentwicklung +25,00 %"

    def test_pence_werden_in_pfund_angezeigt(self, monkeypatch):
        fake_network(
            monkeypatch,
            **{
                "range=1d": meta(
                    regularMarketPrice=12345, chartPreviousClose=12000, currency="GBp"
                ),
                "range=3mo": history_payload(ZWEI_TAGE, [12000, 12345], currency="GBp"),
            },
        )
        assert aktienkurs("SHEL.L", IN_HANDELSWAEHRUNG).value == Decimal("123.45")

    def test_ohne_ezb_kurs_hilft_nur_die_handelswaehrung(self, monkeypatch):
        fake_network(
            monkeypatch,
            **{"range=1d": meta(regularMarketPrice=600, chartPreviousClose=590, currency="TWD")},
        )
        with pytest.raises(CalculationError, match="in Handelswährung"):
            aktienkurs("2330.TW")

    def test_kurs_auch_ohne_kursverlauf(self, monkeypatch):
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
    def test_unbrauchbarer_kurs(self, monkeypatch, antwort):
        fake_network(monkeypatch, **{"range=1d": antwort, "range=3mo": HISTORY})
        with pytest.raises(CalculationError):
            aktienkurs("SAP.DE")

    def test_aktie_braucht_ein_gueltiges_kuerzel(self):
        with pytest.raises(ValidationError):
            rechne("aktienkurs", Decimal("0.5"), IN_EURO)

    def test_kuerzel_mit_sonderzeichen_wird_in_der_adresse_maskiert(self, monkeypatch):
        aufrufe = fake_network(monkeypatch, **{"range=1d": TimeoutError()})
        with pytest.raises(CalculationError):
            aktienkurs("^GDAXI")
        assert "/chart/%5EGDAXI?" in aufrufe[0][0]

    def test_ergebnis_liefert_eindeutige_einzelwerte(self, monkeypatch):
        kurs = meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR")
        netz = {"range=1d": kurs, "range=3mo": HISTORY}
        fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}}, **netz)
        for ergebnis in (umrechnen("EUR", "USD", 100), aktienkurs("SAP.DE")):
            beschriftungen = [item.label for item in ergebnis.items]
            assert beschriftungen and len(beschriftungen) == len(set(beschriftungen))
            assert isinstance(ergebnis.value, Decimal)
            assert ergebnis.value in [item.value for item in ergebnis.items]
