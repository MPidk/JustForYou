"""Bruchrechnung des Grundrechners (Umschalter Bruch/Dezimal, Testfall /T47/)."""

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
def test_ggt_nach_euklid(a, b, ggt):
    assert gcd(a, b) == ggt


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
def test_dezimalzahl_als_gekuerzter_bruch(zahl, text):
    assert fraction_text(zahl) == text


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
def test_zerlegung_in_vorzeichen_zaehler_nenner(zahl, teile):
    assert fraction_parts(zahl) == teile


def test_gemischter_bruch():
    assert mixed_parts(-2.25) == (True, 2, 1, 4)


@pytest.mark.parametrize("zahl", [float("inf"), float("nan")])
def test_keine_zahl_ergibt_keinen_bruch(zahl):
    with pytest.raises(ValidationError):
        fraction_parts(zahl)


def test_bruch_in_dezimalzahl():
    assert fraction_to_decimal(1, 3) == Decimal("0.333333")
    assert fraction_to_decimal(1, 2, whole=1) == Decimal("1.5")
    assert fraction_to_decimal(3, 4, negative=True) == Decimal("-0.75")


def test_bruch_mit_nenner_null():
    with pytest.raises(CalculationError, match="Division durch 0"):
        fraction_to_decimal(1, 0)


def test_bruchteile_ohne_vorzeichen():
    with pytest.raises(ValidationError):
        fraction_to_decimal(-1, 2)
