from decimal import Decimal

import pytest

from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import CalculationError, ValidationError


def rechne(ausdruck):
    return BasicCalculator().calculate(ausdruck)


class BasicCalculatorTest:
    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [
            pytest.param("2 + 4 × 2,6 − 2 × (0,5 − 2)", Decimal("15.4"), id="T10"),
            pytest.param("1 ÷ 3", Decimal("0.333333"), id="T11"),
        ],
    )
    def test_calculate_should_return_expected_result_of_acceptance_test(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [
            ("2+3*4", 14),
            ("(2+3)*4", 20),
            ("10-2-3", 5),
            ("24/4/2", 3),
            ("2 × 3 ÷ 4", Decimal("1.5")),
        ],
    )
    def test_calculate_should_apply_point_before_line_and_left_to_right(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [("-3+5", 2), ("+4", 4), ("2*-3", -6), ("2--3", 5), ("-(2+3)", -5), ("−(−2)", 2)],
    )
    def test_calculate_should_accept_sign_at_start_after_bracket_and_after_operator(
        self, ausdruck, erwartet
    ):
        assert rechne(ausdruck) == erwartet

    def test_calculate_should_resolve_fifty_nested_brackets(self):
        assert rechne("(" * 50 + "1+1" + ")" * 50) == 2

    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [("1/2+1/2", 1), ("3÷1/8", 24), ("−1/8", Decimal("-0.125")), ("1/2.5", Decimal("0.4"))],
    )
    def test_calculate_should_treat_fraction_as_single_number(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    def test_calculate_should_compute_decimal_fractions_exactly(self):
        assert rechne("0,1 + 0,2") == Decimal("0.3")

    @pytest.mark.parametrize(
        "ausdruck", [pytest.param("5 ÷ 0", id="T12"), pytest.param("1/0", id="Bruch")]
    )
    def test_calculate_throws_calculation_error_when_dividing_by_zero(self, ausdruck):
        with pytest.raises(CalculationError, match="Division durch 0"):
            rechne(ausdruck)

    @pytest.mark.parametrize(
        "ausdruck", [pytest.param("(2 + 3", id="T13"), pytest.param("2 + 3)", id="zu")]
    )
    def test_calculate_throws_validation_error_when_bracket_missing(self, ausdruck):
        with pytest.raises(ValidationError, match="Klammer fehlt"):
            rechne(ausdruck)

    @pytest.mark.parametrize(
        "ausdruck",
        [
            pytest.param("2++3", id="Plus nach Operator"),
            pytest.param("2*/3", id="zwei Operatoren"),
            pytest.param("2---3", id="drei Minus"),
            pytest.param("()", id="leere Klammer"),
            pytest.param("2(3)", id="Zahl vor Klammer"),
            pytest.param("(2)3", id="Zahl nach Klammer"),
            pytest.param("2+", id="unvollständig"),
            pytest.param("2 3", id="Operator fehlt"),
            pytest.param("1,2,3", id="zwei Kommas"),
            pytest.param("a+1", id="Buchstabe"),
            pytest.param("*2", id="Operator am Anfang"),
        ],
    )
    def test_calculate_throws_validation_error_when_expression_malformed(self, ausdruck):
        with pytest.raises(ValidationError):
            rechne(ausdruck)

    @pytest.mark.parametrize("ausdruck", ["", "   "])
    def test_calculate_throws_validation_error_when_input_empty(self, ausdruck):
        with pytest.raises(ValidationError, match="nicht leer"):
            rechne(ausdruck)

    def test_calculate_throws_validation_error_when_input_is_no_string(self):
        with pytest.raises(ValidationError, match="String"):
            rechne(15)

    @pytest.mark.parametrize("ausdruck", ["√25", "5!", "2^3"])
    def test_calculate_throws_validation_error_when_scientific_function_used(self, ausdruck):
        with pytest.raises(ValidationError, match="Mathematische Funktionen"):
            rechne(ausdruck)

    @pytest.mark.parametrize(
        "ausdruck",
        [
            pytest.param("9" * 300 + "×" + "9" * 300, id="Ergebnis"),
            pytest.param("1" + "0" * 400 + "*2", id="Zahl"),
        ],
    )
    def test_calculate_throws_calculation_error_when_result_beyond_float_range(self, ausdruck):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne(ausdruck)

    def test_calculate_throws_calculation_error_when_intermediate_result_overflows(self):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne("*".join(["1" + "0" * 300] * 3400))

    def test_validate_should_return_true_for_valid_expression(self):
        assert BasicCalculator().validate("2 × (3 + 4)") is True

    @pytest.mark.parametrize("ausdruck", ["2++3", "(2 + 3", "5 ÷ 0", ""])
    def test_validate_should_return_false_instead_of_raising(self, ausdruck):
        assert BasicCalculator().validate(ausdruck) is False
