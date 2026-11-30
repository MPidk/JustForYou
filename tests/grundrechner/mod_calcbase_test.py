"""Gemeinsame Regeln aller Rechner: Runden, Zahlenformat, Definitionsbereich (/M110/, /F130/)."""

from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import (
    CODE_MAX_LENGTH,
    BranchFunction,
    FunctionResult,
    ParameterDef,
    ValidationError,
    decode_code,
    encode_code,
    format_euro,
    format_number,
    format_plain,
    round_cents,
    round_significant,
    to_decimal,
)


@pytest.mark.parametrize(
    ("zahl", "gerundet"),
    [
        ("0.3333333", "0.333333"),
        ("1.414215", "1.41422"),
        ("1234567", "1.23457E+6"),
        ("0", "0"),
    ],
)
def test_m110_sechs_signifikante_stellen_kaufmaennisch(zahl, gerundet):
    assert round_significant(Decimal(zahl)) == Decimal(gerundet)


def test_cent_werden_kaufmaennisch_gerundet():
    assert round_cents(Decimal("1.005")) == Decimal("1.01")


def test_float_wird_ueber_seine_kurze_darstellung_umgewandelt():
    assert to_decimal(0.1) == Decimal("0.1")


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        ("15.4", "15,4"),
        ("-3", "-3"),
        ("0", "0"),
        ("1234570", "1234570"),
        ("7.25742E+306", "7,25742E+306"),
        ("1E-10", "1E-10"),
    ],
)
def test_zahl_mit_dezimalkomma(zahl, text):
    assert format_number(Decimal(zahl)) == text


def test_betrag_in_euro():
    assert format_euro(Decimal("1050.167")) == "1050,17 €"


def test_zahl_fuer_ausdruecke_ohne_exponent():
    assert format_plain(Decimal("1E-10")) == "0,0000000001"
    assert format_plain(Decimal("-2.5E16")) == "−25000000000000000"


@pytest.mark.parametrize(
    ("definition", "wert"),
    [
        (ParameterDef("Zinssatz", minimum=0), "-5"),
        (ParameterDef("Grundwert", minimum=0, minimum_exclusive=True), "0"),
        (ParameterDef("Prozentsatz", maximum=100), "101"),
        (ParameterDef("Laufzeit", integer=True), "12.5"),
        (ParameterDef("Binärzahl", digits="01"), "102"),
        (ParameterDef("Einheit", choices=("B", "KiB")), "2"),
        (ParameterDef("Zahl"), "Infinity"),
    ],
)
def test_f130_wert_ausserhalb_des_definitionsbereichs(definition, wert):
    with pytest.raises(ValidationError, match=definition.name):
        definition.check(Decimal(wert))


def test_f130_wert_innerhalb_des_definitionsbereichs():
    ParameterDef("Prozentsatz", minimum=0, maximum=100).check(Decimal("100"))
    ParameterDef("Einheit", choices=("B", "KiB")).check(Decimal("1"))


def test_f120_gesperrte_tasten_folgen_aus_dem_definitionsbereich():
    laufzeit = ParameterDef("Laufzeit", minimum=1, integer=True)
    assert (laufzeit.allows_negative, laufzeit.allows_decimal) == (False, False)
    basis = ParameterDef("Basis")
    assert (basis.allows_negative, basis.allows_decimal) == (True, True)


def summe(werte):
    return FunctionResult("Summe", "", sum(werte, Decimal(0)))


SUMME = BranchFunction(
    key="summe",
    title="Summe",
    description="",
    help_text="",
    parameters=(ParameterDef("a", minimum=0), ParameterDef("b", minimum=0)),
    compute=summe,
)


def test_funktion_rechnet_mit_allen_eingaben():
    assert SUMME.run([Decimal(2), Decimal(3)]).value == 5


def test_funktion_rechnet_nicht_mit_fehlenden_eingaben():
    with pytest.raises(ValidationError, match="fehlen"):
        SUMME.run([Decimal(2)])


def test_funktion_prueft_jede_eingabe_erneut():
    with pytest.raises(ValidationError, match="b:"):
        SUMME.run([Decimal(2), Decimal(-3)])


@pytest.mark.parametrize("kuerzel", ["AAPL", "SAP.DE", "BRK-B", "^GDAXI", "Z" * CODE_MAX_LENGTH])
def test_aktienkuerzel_wird_verlustfrei_zur_zahl(kuerzel):
    assert decode_code(encode_code(kuerzel)) == kuerzel


@pytest.mark.parametrize("kuerzel", ["", "aapl", "A B", "Z" * (CODE_MAX_LENGTH + 1)])
def test_ungueltiges_kuerzel(kuerzel):
    with pytest.raises(ValidationError):
        encode_code(kuerzel)


@pytest.mark.parametrize("wert", ["0", "-1", "1.5", "41"])
def test_zahl_ist_kein_kuerzel(wert):
    with pytest.raises(ValidationError):
        decode_code(Decimal(wert))


def test_suchparameter_nimmt_nur_ein_kuerzel_an():
    aktie = ParameterDef("Aktie", search=lambda _text, _timeout: ())
    aktie.check(encode_code("AAPL"))
    with pytest.raises(ValidationError, match="Treffer der Suche"):
        aktie.check(Decimal("1.5"))
