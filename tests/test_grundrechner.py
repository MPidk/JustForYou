import pytest

from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import (
    CalculationError,
    ValidationError,
    format_cents,
    format_euro,
    format_number,
    round_cents,
    round_significant,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.3333333, 0.333333), (1234567.0, 1234570.0), (1.414215, 1.41422), (0, 0.0)],
)
def test_round_significant(value, expected):
    assert round_significant(value) == expected


def test_round_cents_is_commercial():
    assert round_cents(1.005) == 1.01


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (15.4, "15,4"),
        (238.0, "238"),
        (1234570.0, "1234570"),
        (0, "0"),
        (-3.0, "-3"),
        (7.25742e306, "7,25742E+306"),
    ],
)
def test_format_number(value, expected):
    assert format_number(value) == expected


def test_format_money():
    assert format_cents(2) == "2,00"
    assert format_euro(1050.167) == "1050,17 €"


def test_t10_mixed_expression():
    assert BasicCalculator().calculate("2 + 4 × 2,6 − 2 × (0,5 − 2)").value == 15.4


def test_t11_six_significant_digits():
    assert BasicCalculator().calculate("1 ÷ 3").value == 0.333333


def test_t12_division_by_zero():
    with pytest.raises(CalculationError, match="Division durch 0"):
        BasicCalculator().calculate("5 ÷ 0")


def test_t13_missing_bracket():
    with pytest.raises(ValidationError, match="Klammer fehlt"):
        BasicCalculator().calculate("(2 + 3")


def test_surplus_closing_bracket():
    with pytest.raises(ValidationError, match="Klammer fehlt"):
        BasicCalculator().calculate("2 + 3)")


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2+3*4", 14),
        ("(2+3)*4", 20),
        ("-3+5", 2),
        ("2*-3", -6),
        ("2--3", 5),
        ("-(2+3)", -5),
        ("+4", 4),
        ("10-2-3", 5),
        ("24/4/2", 3),
        ("2^3^2", 512),
        ("-2^2", -4),
        ("2^-1", 0.5),
        ("√25+1", 6),
        ("√(9+16)", 5),
        ("5!", 120),
        ("(2+1)!", 6),
        ("2^3!", 64),
        ("-3!", -6),
    ],
)
def test_rules(expression, expected):
    assert BasicCalculator().calculate(expression).value == expected


def test_l80_ten_bracket_levels():
    assert BasicCalculator().calculate("(" * 50 + "1+1" + ")" * 50).value == 2


@pytest.mark.parametrize(
    "expression",
    [
        "2++3",
        "2*/3",
        "2---3",
        "()",
        "2(3)",
        "(2)3",
        "2+",
        "2 3",
        "1,2,3",
        "a+1",
        "(+)",
        "*2",
        "!",
        "2√3",
    ],
)
def test_invalid_expressions(expression):
    calculator = BasicCalculator()
    assert calculator.validate(expression) is False
    with pytest.raises(ValidationError):
        calculator.calculate(expression)


def test_empty_expression():
    with pytest.raises(ValidationError):
        BasicCalculator().calculate("   ")


def test_non_string_expression():
    with pytest.raises(ValidationError):
        BasicCalculator().calculate(5)


def test_validate_valid_expression():
    assert BasicCalculator().validate("1+1") is True


@pytest.mark.parametrize("expression", ["171!", "(-8)^0,5"])
def test_undefined_values_raise_validation_error(expression):
    with pytest.raises(ValidationError):
        BasicCalculator().calculate(expression)


@pytest.mark.parametrize("expression", ["9^9^9", "1" + "0" * 400 + "*2"])
def test_too_large_values_raise_calculation_error(expression):
    with pytest.raises(CalculationError, match="zu groß"):
        BasicCalculator().calculate(expression)


def test_calculate_value_and_module_result():
    calculator = BasicCalculator()
    assert calculator.calculate_value("1+1") == 2
    assert calculator.use_module_result(calculator.calculate("2+2")) == 4


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("8/1+2", 10),
        ("3÷1/8", 24),
        ("2^1/2", 1.41421),
        ("3/8^2", 0.140625),
        ("1/2+1/2", 1),
        ("−1/8", -0.125),
        ("1/2.5", 0.4),
        ("5!/2", 60),
        ("24÷4÷2", 3),
    ],
)
def test_fraction_is_one_number(expression, expected):
    assert BasicCalculator().calculate(expression).value == expected


def test_fraction_with_zero_denominator():
    with pytest.raises(CalculationError, match="Division durch 0"):
        BasicCalculator().calculate("1/0")
