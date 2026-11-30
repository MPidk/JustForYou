from decimal import Decimal

import pytest

from branchenmodule import mod_mathfunctions
from branchenmodule.mod_mathfunctions import (
    exponential,
    factorial,
    integer_power,
    natural_log,
    power_value,
    primes_between,
    square_root,
    whole_limits,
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


@pytest.mark.parametrize(("n", "erwartet"), [(0, 1), (1, 1), (5, 120), (10, 3628800)])
def test_factorial_should_multiply_all_numbers_from_one_to_n(n, erwartet):
    assert factorial(n) == erwartet


@pytest.mark.parametrize("x", [Decimal(n) for n in ("2", "0.0001", "12345.678", "1E300")])
def test_square_root_should_match_decimal_reference_to_twenty_digits(x):
    assert round_significant(square_root(x), 20) == round_significant(x.sqrt(), 20)


def test_square_root_should_return_zero_for_zero():
    assert square_root(Decimal(0)) == 0


def test_square_root_throws_validation_error_when_value_negative():
    with pytest.raises(ValidationError, match="negativen Zahl"):
        square_root(Decimal(-4))


@pytest.mark.parametrize(
    ("basis", "exponent", "erwartet"),
    [
        (Decimal("1.5"), 7, Decimal("1.5") ** 7),
        (Decimal(3), -3, Decimal(1) / 27),
        (Decimal(2), 0, Decimal(1)),
    ],
)
def test_integer_power_should_square_and_multiply(basis, exponent, erwartet):
    assert integer_power(basis, exponent) == erwartet


@pytest.mark.parametrize("zahl", [Decimal("0.000123"), Decimal(1), Decimal("1234.5")])
def test_exponential_should_reverse_natural_log(zahl):
    assert round_significant(exponential(natural_log(zahl))) == zahl


@pytest.mark.parametrize(
    ("basis", "exponent"),
    [("2", "0.5"), ("27", "0.333333"), ("0.001", "0.25"), ("123.456", "-2.75"), ("1E300", "0.5")],
)
def test_power_value_should_match_decimal_reference(basis, exponent):
    basis, exponent = Decimal(basis), Decimal(exponent)
    assert round_significant(power_value(basis, exponent)) == round_significant(basis**exponent)


@pytest.mark.parametrize(
    ("unten", "oben", "primzahlen"),
    [
        (0, 30, [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]),
        (10, 30, [11, 13, 17, 19, 23, 29]),
        (24, 28, []),
        (0, 1, []),
    ],
)
def test_primes_between_should_return_primes_within_limits(unten, oben, primzahlen):
    assert primes_between(unten, oben) == primzahlen


def test_whole_limits_should_round_lower_limit_up_and_upper_limit_down():
    assert whole_limits(Decimal("2.5"), Decimal("10.7")) == (3, 10)
    assert whole_limits(Decimal(3), Decimal(10)) == (3, 10)


class MathModuleTest:
    def test_functions_should_offer_factorial_root_power_and_primes(self):
        keys = [f.key for f in mod_mathfunctions.branch_module().functions()]
        assert keys == ["fakultaet", "quadratwurzel", "potenz", "primzahlen"]

    def test_branch_name_should_be_mathe_rechner(self):
        assert mod_mathfunctions.branch_module().branch_name == "Mathe-Rechner"

    @pytest.mark.parametrize(
        ("n", "erwartet"), [pytest.param(5, 120, id="T40"), pytest.param(0, 1, id="T41")]
    )
    def test_fakultaet_should_return_n_factorial(self, n, erwartet):
        ergebnis = rechne("fakultaet", n)
        assert ergebnis.value == erwartet
        assert ergebnis.task == f"Fakultät: {n}!"

    def test_fakultaet_should_round_170_factorial_to_six_significant_digits(self):
        assert rechne("fakultaet", 170).value == Decimal("7.25742E+306")

    def test_fakultaet_should_lock_comma_key_for_n(self):
        assert funktion("fakultaet").parameter(0, []).allows_decimal is False

    @pytest.mark.parametrize(
        "n", [pytest.param(Decimal("2.5"), id="T42"), pytest.param(171, id="über 170")]
    )
    def test_fakultaet_throws_validation_error_when_n_not_allowed(self, n):
        with pytest.raises(ValidationError, match="n:"):
            rechne("fakultaet", n)

    @pytest.mark.parametrize(
        ("x", "wurzel"),
        [
            pytest.param(2, Decimal("1.41421"), id="T43"),
            (0, 0),
            (Decimal("0.0001"), Decimal("0.01")),
            (Decimal("1E300"), Decimal("1E150")),
        ],
    )
    def test_quadratwurzel_should_return_root_rounded_to_six_digits(self, x, wurzel):
        assert rechne("quadratwurzel", x).value == wurzel

    def test_quadratwurzel_should_describe_task_with_root_sign(self):
        assert rechne("quadratwurzel", 2).task == "Quadratwurzel: √2"

    @pytest.mark.parametrize("x", [pytest.param(-4, id="T44")])
    def test_quadratwurzel_throws_validation_error_when_radicand_negative(self, x):
        with pytest.raises(ValidationError, match="Radikand"):
            rechne("quadratwurzel", x)

    @pytest.mark.parametrize(
        ("basis", "exponent", "potenz"),
        [
            pytest.param(2, -2, Decimal("0.25"), id="T45"),
            (-2, 3, -8),
            (2, Decimal("0.5"), Decimal("1.41421")),
            (5, 0, 1),
            (0, Decimal("0.5"), 0),
        ],
    )
    def test_potenz_should_raise_base_to_exponent(self, basis, exponent, potenz):
        assert rechne("potenz", basis, exponent).value == potenz

    def test_potenz_should_describe_task(self):
        assert rechne("potenz", 2, -2).task == "Potenz: 2 hoch -2"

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

    @pytest.mark.parametrize(
        "exponent", [400, Decimal("400.5"), 1_000_000, Decimal("1000000.5")]
    )
    def test_potenz_throws_calculation_error_when_result_too_large(self, exponent):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne("potenz", 10, exponent)

    def test_potenz_check_should_wait_until_both_values_entered(self):
        assert funktion("potenz").check([Decimal(0)]) is None

    @pytest.mark.parametrize("grenzen", [pytest.param((10, 30), id="T46")])
    def test_primzahlen_should_list_primes_and_count_them(self, grenzen):
        ergebnis = rechne("primzahlen", *grenzen)
        assert ergebnis.result == "11, 13, 17, 19, 23, 29"
        assert ergebnis.value == 6
        assert ergebnis.items[1].entries == ("11", "13", "17", "19", "23", "29")

    @pytest.mark.parametrize(
        ("unten", "oben", "text"),
        [
            (Decimal("2.5"), Decimal("10.7"), "3, 5, 7"),
            (0, 2, "2"),
            (24, 28, "keine Primzahl"),
        ],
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
