import re
from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import (
    CODE_MAX_LENGTH,
    MAX_VALUE,
    BranchFunction,
    FunctionResult,
    ParameterDef,
    ValidationError,
    decode_code,
    encode_code,
    format_euro,
    format_number,
    format_plain,
    is_representable,
    round_cents,
    round_significant,
    to_decimal,
)


def keine_suche(_text, _timeout):
    return ()


def summe(werte):
    return FunctionResult("Summe", "", sum(werte, Decimal(0)))


def summenfunktion():
    parameter = (ParameterDef("a", minimum=0), ParameterDef("b", minimum=0))
    return BranchFunction("summe", "Summe", "", "", parameter, summe)


def test_to_decimal_should_convert_float_via_shortest_representation():
    assert to_decimal(0.1) == Decimal("0.1")


def test_is_representable_should_accept_float_maximum():
    assert is_representable(MAX_VALUE)


def test_is_representable_should_reject_value_beyond_float_maximum():
    assert not is_representable(MAX_VALUE * 10)


@pytest.mark.parametrize(
    ("zahl", "gerundet"),
    [
        pytest.param("0.3333333", "0.333333", id="T11"),
        ("1.414215", "1.41422"),
        ("1234567", "1.23457E+6"),
    ],
)
def test_round_significant_should_round_half_up_to_six_significant_digits(zahl, gerundet):
    assert round_significant(Decimal(zahl)) == Decimal(gerundet)


@pytest.mark.parametrize(("betrag", "gerundet"), [("1.005", "1.01"), ("1.004", "1.00")])
def test_round_cents_should_round_half_up_to_cents(betrag, gerundet):
    assert round_cents(Decimal(betrag)) == Decimal(gerundet)


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        ("15.4", "15,4"),
        ("999999999999999", "999999999999999"),
        ("1E+15", "1E+15"),
        ("-7.25742E+306", "-7,25742E+306"),
        ("0.000000001", "0,000000001"),
        ("1E-10", "1E-10"),
    ],
)
def test_format_number_should_use_exponent_only_from_1e15_or_below_1e_minus_9(zahl, text):
    assert format_number(Decimal(zahl)) == text


def test_format_plain_should_write_large_negative_numbers_with_typographic_minus():
    assert format_plain(Decimal("-2.5E16")) == "−25000000000000000"


@pytest.mark.parametrize(("betrag", "text"), [("12.5", "12,50 €"), ("1050.167", "1050,17 €")])
def test_format_euro_should_round_to_cents_with_comma_and_euro_sign(betrag, text):
    assert format_euro(Decimal(betrag)) == text


@pytest.mark.parametrize("kuerzel", ["SAP.DE", "Z" * CODE_MAX_LENGTH])
def test_encode_code_should_be_reversed_by_decode_code(kuerzel):
    assert decode_code(encode_code(kuerzel)) == kuerzel


@pytest.mark.parametrize("kuerzel", ["aapl", "Z" * (CODE_MAX_LENGTH + 1)])
def test_encode_code_throws_validation_error_when_code_invalid(kuerzel):
    with pytest.raises(ValidationError, match="kein gültiges Kürzel"):
        encode_code(kuerzel)


@pytest.mark.parametrize(
    "wert",
    [pytest.param(Decimal("1.5"), id="Bruch"), pytest.param(Decimal(41), id="Ziffer 0")],
)
def test_decode_code_throws_validation_error_when_value_is_no_code(wert):
    with pytest.raises(ValidationError, match="kein gültiges Kürzel"):
        decode_code(wert)


class ParameterDefTest:
    @pytest.mark.parametrize("wert", [Decimal(0), Decimal(100)])
    def test_check_should_accept_limits_of_range(self, wert):
        assert ParameterDef("Satz", minimum=0, maximum=100).check(wert) is None

    @pytest.mark.parametrize(
        ("definition", "wert", "meldung"),
        [
            pytest.param(
                ParameterDef("Zahl"), "Infinity", "Zahl: Bitte eine gültige Zahl eingeben.",
                id="unendlich",
            ),
            pytest.param(
                ParameterDef("Zins", "%", minimum=0), "-5", "Zins: Erlaubt ist eine Zahl ab 0 %.",
                id="unter Minimum",
            ),
            pytest.param(
                ParameterDef("Grundwert", minimum=0, minimum_exclusive=True), "0",
                "Grundwert: Erlaubt ist eine Zahl größer als 0.", id="auf ausgeschlossenem Minimum",
            ),
            pytest.param(
                ParameterDef("Satz", minimum=0, maximum=100), "101",
                "Satz: Erlaubt ist eine Zahl von 0 bis 100.", id="über Maximum",
            ),
            pytest.param(
                ParameterDef("Laufzeit", integer=True), "12.5",
                "Laufzeit: Erlaubt ist eine ganze Zahl.", id="keine ganze Zahl",
            ),
            pytest.param(
                ParameterDef("Einheit", choices=("B", "KiB")), "2",
                "Einheit: Bitte eine Auswahl treffen.", id="Auswahl außerhalb",
            ),
            pytest.param(
                ParameterDef("Aktie", search=keine_suche), "1.5",
                "Aktie: Bitte einen Treffer der Suche wählen.", id="kein Suchtreffer",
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

    def test_run_throws_validation_error_when_any_input_outside_range(self):
        with pytest.raises(ValidationError, match="^b:"):
            summenfunktion().run([Decimal(2), Decimal(-3)])
