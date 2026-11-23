from decimal import Decimal

import pytest

from grundrechner import mod_basiccalc
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import (
    CalculationError,
    ValidationError,
    format_cents,
    format_euro,
    format_number,
    round_cents,
    round_significant,
    to_decimal,
)
from grundrechner.mod_fractions import (
    fraction_parts,
    fraction_text,
    fraction_to_decimal,
    gcd,
    mixed_parts,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.3333333, 0.333333), (1234567.0, 1234570.0), (1.414215, 1.41422), (0, 0.0)],
)
def test_round_significant(value, expected):
    assert round_significant(value) == to_decimal(expected)


def test_round_cents_is_commercial():
    assert round_cents(1.005) == Decimal("1.01")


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
    assert BasicCalculator().calculate("2 + 4 × 2,6 − 2 × (0,5 − 2)") == Decimal("15.4")


def test_t11_six_significant_digits():
    assert BasicCalculator().calculate("1 ÷ 3") == Decimal("0.333333")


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
        ("2 × 3 ÷ 4", 1.5),
        ("-2*3", -6),
        ("−(−2)", 2),
    ],
)
def test_rules(expression, expected):
    assert BasicCalculator().calculate(expression) == to_decimal(expected)


def test_l80_ten_bracket_levels():
    assert BasicCalculator().calculate("(" * 10 + "1+1" + ")" * 10) == 2
    assert BasicCalculator().calculate("(" * 50 + "1+1" + ")" * 50) == 2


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
    ],
)
def test_invalid_expressions(expression):
    calculator = BasicCalculator()
    assert calculator.validate(expression) is False
    with pytest.raises(ValidationError):
        calculator.calculate(expression)


@pytest.mark.parametrize(
    ("expression", "name"),
    [
        ("√25", "Wurzel"),
        ("√(9+16)", "Wurzel"),
        ("5!", "Fakultät"),
        ("(2+1)!", "Fakultät"),
        ("2^3", "Potenz"),
        ("2^-1", "Potenz"),
        ("!", "Fakultät"),
        ("2√3", "Wurzel"),
    ],
)
def test_a20_scientific_characters_are_rejected(expression, name):
    calculator = BasicCalculator()
    assert calculator.validate(expression) is False
    with pytest.raises(ValidationError, match=f"{name}.*nicht erlaubt"):
        calculator.calculate(expression)


def test_rejected_character_message_names_allowed_characters():
    with pytest.raises(ValidationError) as error:
        BasicCalculator().calculate("2^2")
    assert "+ − × ÷" in str(error.value)
    assert "Mathematische Funktionen" in str(error.value)


def test_basic_calculator_has_no_math_functions():
    assert not hasattr(mod_basiccalc, "MathFunctions")
    assert not hasattr(BasicCalculator(), "math_functions")


def test_empty_expression():
    with pytest.raises(ValidationError):
        BasicCalculator().calculate("   ")


def test_non_string_expression():
    with pytest.raises(ValidationError):
        BasicCalculator().calculate(5)


def test_validate_valid_expression():
    assert BasicCalculator().validate("1+1") is True


@pytest.mark.parametrize("expression", ["9" * 300 + "*" + "9" * 300, "1" + "0" * 400 + "*2"])
def test_too_large_values_raise_calculation_error(expression):
    with pytest.raises(CalculationError, match="zu groß"):
        BasicCalculator().calculate(expression)


def test_calculate_returns_exact_decimal():
    assert BasicCalculator().calculate("0,1 + 0,2") == Decimal("0.3")
    assert isinstance(BasicCalculator().calculate("1+1"), Decimal)


def test_huge_result_is_calculation_error():
    with pytest.raises(CalculationError, match="zu groß"):
        BasicCalculator().calculate("9" * 300 + "×" + "9" * 300)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("8/1+2", 10),
        ("3÷1/8", 24),
        ("3/8*2", 0.75),
        ("1/2+1/2", 1),
        ("−1/8", -0.125),
        ("1/2.5", 0.4),
        ("24÷4÷2", 3),
        ("2×3/4", 1.5),
    ],
)
def test_fraction_is_one_number(expression, expected):
    assert BasicCalculator().calculate(expression) == to_decimal(expected)


def test_fraction_with_zero_denominator():
    with pytest.raises(CalculationError, match="Division durch 0"):
        BasicCalculator().calculate("1/0")


@pytest.mark.parametrize(
    ("first", "second", "expected"), [(12, 18, 6), (7, 0, 7), (0, 5, 5), (-12, 18, 6), (17, 5, 1)]
)
def test_gcd_euclid(first, second, expected):
    assert gcd(first, second) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.125, (False, 1, 8)),
        (-0.75, (True, 3, 4)),
        (0, (False, 0, 1)),
        (-0.0, (False, 0, 1)),
        (2.0, (False, 2, 1)),
        (1e20, (False, 10**20, 1)),
        (0.333333, (False, 333333, 1000000)),
    ],
)
def test_fraction_parts(value, expected):
    assert fraction_parts(value) == expected


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_fraction_parts_rejects_invalid(value):
    with pytest.raises(ValidationError):
        fraction_parts(value)


def test_mixed_parts():
    assert mixed_parts(1.5) == (False, 1, 1, 2)
    assert mixed_parts(-2.25) == (True, 2, 1, 4)
    assert mixed_parts(0.5) == (False, 0, 1, 2)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.125, "1/8"),
        (1.5, "3/2 = 1 1/2"),
        (-0.75, "-3/4"),
        (-2.25, "-9/4 = -2 1/4"),
        (3.0, "3"),
        (0, "0"),
    ],
)
def test_fraction_text(value, expected):
    assert fraction_text(value) == expected


def test_fraction_text_custom_minus():
    assert fraction_text(-0.5, minus="−") == "−1/2"


def test_fraction_to_decimal():
    assert fraction_to_decimal(1, 3) == Decimal("0.333333")
    assert fraction_to_decimal(1, 2, whole=1) == Decimal("1.5")
    assert fraction_to_decimal(3, 4, negative=True) == Decimal("-0.75")
    with pytest.raises(CalculationError, match="Division durch 0"):
        fraction_to_decimal(1, 0)
    with pytest.raises(ValidationError):
        fraction_to_decimal(-1, 2)


def test_format_plain_never_uses_exponent():
    from grundrechner.mod_calcbase import format_plain

    assert format_plain(1e-10) == "0,0000000001"
    assert format_plain(-2.5e16) == "−25000000000000000"
    assert format_plain(36.0) == "36"
    assert BasicCalculator().calculate(f"({format_plain(1e-10)})×2") == Decimal("2E-10")
