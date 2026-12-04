import re
from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import (
    BranchFunction,
    FunctionResult,
    ParameterDef,
    ValidationError,
    decode_code,
    encode_code,
    format_euro,
    format_number,
    round_cents,
    round_significant,
    to_decimal,
)

ZAHL = ParameterDef("Zahl")
ZINS = ParameterDef("Zins", "%", minimum=0)
GRUNDWERT = ParameterDef("Grundwert", minimum=0, minimum_exclusive=True)
SATZ = ParameterDef("Satz", minimum=0, maximum=100)
LAUFZEIT = ParameterDef("Laufzeit", integer=True)


def summe(werte):
    return FunctionResult("Summe", "", sum(werte, Decimal(0)))


def summenfunktion():
    return BranchFunction("summe", "Summe", "", "", (ZAHL, ZAHL), summe)


def test_to_decimal_should_convert_float_via_shortest_representation():
    assert to_decimal(0.1) == Decimal("0.1")


@pytest.mark.parametrize(("zahl", "gerundet"), [("1.414215", "1.41422"), ("1234567", "1.23457E+6")])
def test_round_significant_should_round_half_up_to_six_significant_digits(zahl, gerundet):
    assert round_significant(Decimal(zahl)) == Decimal(gerundet)


def test_round_cents_should_round_half_up():
    assert round_cents(Decimal("1.005")) == Decimal("1.01")


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        pytest.param("15.4", "15,4", id="Dezimalkomma"),
        pytest.param("999999999999999", "999999999999999", id="unter 1E15"),
        pytest.param("1E+15", "1E+15", id="ab 1E15"),
        pytest.param("1E-10", "1E-10", id="unter 1E-9"),
    ],
)
def test_format_number_should_use_exponent_only_from_1e15_or_below_1e_minus_9(zahl, text):
    assert format_number(Decimal(zahl)) == text


def test_format_euro_should_round_to_cents_with_comma_and_euro_sign():
    assert format_euro(Decimal("1050.167")) == "1050,17 €"


def test_encode_code_should_be_reversed_by_decode_code():
    assert decode_code(encode_code("SAP.DE")) == "SAP.DE"


def test_encode_code_throws_validation_error_when_code_invalid():
    with pytest.raises(ValidationError, match="kein gültiges Kürzel"):
        encode_code("aapl")


class ParameterDefTest:
    @pytest.mark.parametrize(
        ("definition", "wert", "meldung"),
        [
            pytest.param(
                ZAHL, "Infinity", "Zahl: Bitte eine gültige Zahl eingeben.", id="unendlich"
            ),
            pytest.param(ZINS, "-5", "Zins: Erlaubt ist eine Zahl ab 0 %.", id="unter Minimum"),
            pytest.param(
                GRUNDWERT, "0", "Grundwert: Erlaubt ist eine Zahl größer als 0.", id="auf Minimum"
            ),
            pytest.param(
                SATZ, "101", "Satz: Erlaubt ist eine Zahl von 0 bis 100.", id="über Maximum"
            ),
            pytest.param(
                LAUFZEIT, "12.5", "Laufzeit: Erlaubt ist eine ganze Zahl.", id="keine ganze Zahl"
            ),
        ],
    )
    def test_check_throws_validation_error_when_value_invalid(self, definition, wert, meldung):
        with pytest.raises(ValidationError, match=f"^{re.escape(meldung)}$"):
            definition.check(Decimal(wert))


class BranchFunctionTest:
    def test_run_should_compute_result_from_all_inputs(self):
        assert summenfunktion().run([Decimal(2), Decimal(3)]).value == 5

    def test_run_throws_validation_error_when_inputs_missing(self):
        with pytest.raises(ValidationError, match="fehlen"):
            summenfunktion().run([Decimal(2)])
