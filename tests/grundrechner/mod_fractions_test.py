from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import CalculationError
from grundrechner.mod_fractions import fraction_text, fraction_to_decimal


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        pytest.param(0.125, "1/8", id="T47 Pflichtenheft"),
        pytest.param(-2.25, "-9/4 = -2 1/4", id="negativ und gemischt"),
        pytest.param(3, "3", id="ganze Zahl"),
    ],
)
def test_fraction_text_should_show_reduced_and_mixed_fraction(zahl, text):
    assert fraction_text(zahl) == text


def test_fraction_to_decimal_should_round_to_six_significant_digits():
    assert fraction_to_decimal(1, 3) == Decimal("0.333333")


def test_fraction_to_decimal_should_convert_negative_mixed_fraction():
    assert fraction_to_decimal(1, 2, whole=1, negative=True) == Decimal("-1.5")


def test_fraction_to_decimal_throws_calculation_error_when_denominator_zero():
    with pytest.raises(CalculationError, match="Division durch 0"):
        fraction_to_decimal(1, 0)
