from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import CalculationError, ValidationError
from grundrechner.mod_fractions import (
    fraction_parts,
    fraction_text,
    fraction_to_decimal,
    gcd,
    mixed_parts,
)


@pytest.mark.parametrize(
    ("a", "b", "ggt"), [(12, 18, 6), (17, 5, 1), (7, 0, 7), (0, 5, 5), (-12, 18, 6)]
)
def test_gcd_should_return_greatest_common_divisor(a, b, ggt):
    assert gcd(a, b) == ggt


@pytest.mark.parametrize(
    ("zahl", "teile"),
    [
        (0.125, (False, 1, 8)),
        (-0.75, (True, 3, 4)),
        (-0.0, (False, 0, 1)),
        (2, (False, 2, 1)),
        (Decimal("1E20"), (False, 10**20, 1)),
    ],
)
def test_fraction_parts_should_split_into_sign_and_reduced_fraction(zahl, teile):
    assert fraction_parts(zahl) == teile


@pytest.mark.parametrize("zahl", [float("inf"), float("nan")])
def test_fraction_parts_throws_validation_error_when_value_not_finite(zahl):
    with pytest.raises(ValidationError, match="gültige Zahl"):
        fraction_parts(zahl)


@pytest.mark.parametrize(
    ("zahl", "teile"), [(1.5, (False, 1, 1, 2)), (-2.25, (True, 2, 1, 4)), (3, (False, 3, 0, 1))]
)
def test_mixed_parts_should_split_into_whole_and_proper_fraction(zahl, teile):
    assert mixed_parts(zahl) == teile


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        pytest.param(0.125, "1/8", id="T47"),
        (-0.75, "-3/4"),
        (1.5, "3/2 = 1 1/2"),
        (-2.25, "-9/4 = -2 1/4"),
        (3, "3"),
        (0, "0"),
    ],
)
def test_fraction_text_should_show_reduced_and_mixed_fraction(zahl, text):
    assert fraction_text(zahl) == text


def test_fraction_text_should_use_given_minus_sign():
    assert fraction_text(-0.75, minus="−") == "−3/4"


@pytest.mark.parametrize(
    ("bruch", "erwartet"),
    [
        ({"numerator": 1, "denominator": 3}, Decimal("0.333333")),
        ({"numerator": 1, "denominator": 2, "whole": 1}, Decimal("1.5")),
        ({"numerator": 3, "denominator": 4, "negative": True}, Decimal("-0.75")),
    ],
)
def test_fraction_to_decimal_should_round_to_six_significant_digits(bruch, erwartet):
    assert fraction_to_decimal(**bruch) == erwartet


def test_fraction_to_decimal_throws_calculation_error_when_denominator_zero():
    with pytest.raises(CalculationError, match="Division durch 0"):
        fraction_to_decimal(1, 0)


@pytest.mark.parametrize(("zaehler", "nenner", "ganze"), [(-1, 2, 0), (1, -2, 0), (1, 2, -1)])
def test_fraction_to_decimal_throws_validation_error_when_part_negative(zaehler, nenner, ganze):
    with pytest.raises(ValidationError, match="ohne Vorzeichen"):
        fraction_to_decimal(zaehler, nenner, whole=ganze)
