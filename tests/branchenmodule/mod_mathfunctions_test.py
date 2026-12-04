from decimal import Decimal

import pytest

from branchenmodule import mod_mathfunctions
from branchenmodule.mod_mathfunctions import (
    exponential,
    integer_power,
    natural_log,
    power_value,
    primes_between,
    square_root,
)
from grundrechner.mod_calcbase import (
    CalculationError,
    ValidationError,
    round_significant,
    to_decimal,
)


def funktion(key):
    return mod_mathfunctions.branch_module().function(key)


def rechne(key, *werte):
    return funktion(key).run([to_decimal(wert) for wert in werte])


@pytest.mark.parametrize("x", [Decimal("2"), Decimal("1E300")])
def test_square_root_should_match_decimal_reference_to_twenty_digits(x):
    assert round_significant(square_root(x), 20) == round_significant(x.sqrt(), 20)


def test_square_root_should_return_zero_for_zero():
    assert square_root(Decimal(0)) == 0


def test_square_root_throws_validation_error_when_value_negative():
    with pytest.raises(ValidationError, match="negativen Zahl"):
        square_root(Decimal(-4))


@pytest.mark.parametrize(
    ("basis", "exponent", "erwartet"),
    [(Decimal("1.5"), 7, Decimal("1.5") ** 7), (Decimal(3), -3, Decimal(1) / 27)],
)
def test_integer_power_should_square_and_multiply(basis, exponent, erwartet):
    assert integer_power(basis, exponent) == erwartet


@pytest.mark.parametrize("zahl", [Decimal("0.000123"), Decimal("1234.5")])
def test_exponential_should_reverse_natural_log(zahl):
    assert round_significant(exponential(natural_log(zahl))) == zahl


@pytest.mark.parametrize(("basis", "exponent"), [("2", "0.5"), ("123.456", "-2.75")])
def test_power_value_should_match_decimal_reference(basis, exponent):
    basis, exponent = Decimal(basis), Decimal(exponent)
    assert round_significant(power_value(basis, exponent)) == round_significant(basis**exponent)


def test_primes_between_should_return_primes_within_limits():
    assert primes_between(0, 30) == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]


class MathModuleTest:
    @pytest.mark.parametrize(
        ("n", "erwartet"),
        [pytest.param(5, 120, id="T40 Pflichtenheft"), pytest.param(0, 1, id="T41 Pflichtenheft")],
    )
    def test_fakultaet_should_return_n_factorial(self, n, erwartet):
        assert rechne("fakultaet", n).value == erwartet

    def test_fakultaet_should_round_170_factorial_to_six_significant_digits(self):
        assert rechne("fakultaet", 170).value == Decimal("7.25742E+306")

    @pytest.mark.parametrize("n", [pytest.param(Decimal("2.5"), id="T42 Pflichtenheft")])
    def test_fakultaet_should_lock_comma_key_and_reject_decimal_n(self, n):
        assert funktion("fakultaet").parameter(0, []).allows_decimal is False
        with pytest.raises(ValidationError, match="n:"):
            rechne("fakultaet", n)

    def test_fakultaet_throws_validation_error_when_n_above_170(self):
        with pytest.raises(ValidationError, match="n:"):
            rechne("fakultaet", 171)

    @pytest.mark.parametrize("x", [pytest.param(2, id="T43 Pflichtenheft")])
    def test_quadratwurzel_should_return_root_rounded_to_six_digits(self, x):
        assert rechne("quadratwurzel", x).value == Decimal("1.41421")

    @pytest.mark.parametrize("x", [pytest.param(-4, id="T44 Pflichtenheft")])
    def test_quadratwurzel_throws_validation_error_when_radicand_negative(self, x):
        with pytest.raises(ValidationError, match="Radikand"):
            rechne("quadratwurzel", x)

    @pytest.mark.parametrize(
        ("basis", "exponent", "potenz"),
        [pytest.param(2, -2, Decimal("0.25"), id="T45 Pflichtenheft"), (-2, 3, -8)],
    )
    def test_potenz_should_raise_base_to_exponent(self, basis, exponent, potenz):
        assert rechne("potenz", basis, exponent).value == potenz

    @pytest.mark.parametrize(
        ("basis", "exponent", "meldung"),
        [
            pytest.param(0, -1, "negativen Exponenten", id="0 hoch negativ"),
            pytest.param(-4, Decimal("0.5"), "ganzzahligem Exponenten", id="negativ hoch Bruch"),
        ],
    )
    def test_potenz_throws_validation_error_when_outside_domain(self, basis, exponent, meldung):
        with pytest.raises(ValidationError, match=meldung):
            rechne("potenz", basis, exponent)

    @pytest.mark.parametrize("exponent", [400, Decimal("400.5")])
    def test_potenz_throws_calculation_error_when_result_too_large(self, exponent):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne("potenz", 10, exponent)

    @pytest.mark.parametrize("grenzen", [pytest.param((10, 30), id="T46 Pflichtenheft")])
    def test_primzahlen_should_list_primes_and_count_them(self, grenzen):
        ergebnis = rechne("primzahlen", *grenzen)
        assert ergebnis.result == "11, 13, 17, 19, 23, 29"
        assert ergebnis.value == 6

    @pytest.mark.parametrize(
        ("unten", "oben", "text"),
        [(Decimal("2.5"), Decimal("10.7"), "3, 5, 7"), (24, 28, "keine Primzahl")],
    )
    def test_primzahlen_should_search_whole_numbers_between_limits(self, unten, oben, text):
        assert rechne("primzahlen", unten, oben).result == text

    def test_primzahlen_should_find_78498_primes_up_to_one_million(self):
        assert rechne("primzahlen", 0, 1_000_000).value == 78498

    @pytest.mark.parametrize(
        ("unten", "oben"),
        [
            pytest.param(30, 10, id="Untergrenze über Obergrenze"),
            pytest.param(0, 1_000_001, id="über einer Million"),
            pytest.param(-1, 5, id="negativ"),
        ],
    )
    def test_primzahlen_throws_validation_error_when_limits_invalid(self, unten, oben):
        with pytest.raises(ValidationError):
            rechne("primzahlen", unten, oben)
