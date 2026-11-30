"""Mathematische Funktionen (/F400/–/F430/, /T40/–/T46/), ohne math-Bibliothek (/M140/)."""

from decimal import Decimal

import pytest

from branchenmodule import mod_mathfunctions
from branchenmodule.mod_mathfunctions import (
    exponential,
    integer_power,
    natural_log,
    power_value,
)
from grundrechner.mod_calcbase import (
    CalculationError,
    ValidationError,
    round_significant,
    to_decimal,
)


def rechne(key, *werte, modus=None):
    funktion = mod_mathfunctions.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def parameter(key, index, *bisher, modus=None):
    funktion = mod_mathfunctions.branch_module().function(key, modus)
    return funktion.parameter(index, [to_decimal(wert) for wert in bisher])


def ergebnis(funktion, *werte):
    return rechne(funktion, *werte).value


@pytest.mark.parametrize(
    ("basis", "exponent"),
    [("2", "0.5"), ("27", "0.333333"), ("0.001", "0.25"), ("123.456", "-2.75"), ("1E300", "0.5")],
)
def test_m140_eigene_reihen_stimmen_mit_der_referenz_ueberein(basis, exponent):
    basis, exponent = Decimal(basis), Decimal(exponent)
    assert round_significant(power_value(basis, exponent)) == round_significant(basis**exponent)


def test_m140_eigener_logarithmus_und_exponentialfunktion_sind_umkehrbar():
    for zahl in (Decimal("0.000123"), Decimal(1), Decimal("1234.5")):
        assert round_significant(exponential(natural_log(zahl))) == zahl


def test_m140_ganzzahlige_potenz_durch_quadrieren():
    assert integer_power(Decimal(3), -3) == Decimal(1) / 27
    assert integer_power(Decimal("1.5"), 7) == Decimal("1.5") ** 7


class MathModuleTest:
    @pytest.mark.parametrize(
        ("n", "fakultaet"), [pytest.param(5, 120, id="T40"), pytest.param(0, 1, id="T41")]
    )
    def test_fakultaet(self, n, fakultaet):
        assert ergebnis("fakultaet", n) == fakultaet

    def test_t42_fakultaet_nur_fuer_ganze_zahlen(self):
        assert parameter("fakultaet", 0).allows_decimal is False
        with pytest.raises(ValidationError):
            ergebnis("fakultaet", Decimal("2.5"))

    def test_l70_fakultaet_bis_170(self):
        assert ergebnis("fakultaet", 170) == Decimal("7.25742E+306")
        with pytest.raises(ValidationError, match="170"):
            ergebnis("fakultaet", 171)

    @pytest.mark.parametrize(
        ("x", "wurzel"),
        [
            pytest.param(2, Decimal("1.41421"), id="T43"),
            (0, 0),
            (Decimal("0.0001"), Decimal("0.01")),
            (Decimal("1E300"), Decimal("1E150")),
        ],
    )
    def test_quadratwurzel_nach_heron(self, x, wurzel):
        assert ergebnis("quadratwurzel", x) == wurzel

    def test_t44_quadratwurzel_einer_negativen_zahl(self):
        with pytest.raises(ValidationError):
            ergebnis("quadratwurzel", -4)

    @pytest.mark.parametrize(
        ("basis", "exponent", "potenz"),
        [
            pytest.param(2, -2, Decimal("0.25"), id="T45"),
            (-2, 3, -8),
            (2, Decimal("0.5"), Decimal("1.41421")),
            (5, 0, 1),
        ],
    )
    def test_potenz(self, basis, exponent, potenz):
        assert ergebnis("potenz", basis, exponent) == potenz

    @pytest.mark.parametrize(
        ("basis", "exponent"),
        [
            pytest.param(0, -1, id="0 hoch negativ"),
            pytest.param(-4, Decimal("0.5"), id="Wurzel aus negativ"),
        ],
    )
    def test_potenz_ausserhalb_des_definitionsbereichs(self, basis, exponent):
        with pytest.raises(ValidationError):
            ergebnis("potenz", basis, exponent)

    @pytest.mark.parametrize("exponent", [400, Decimal("400.5")])
    def test_zu_grosse_potenz(self, exponent):
        with pytest.raises(CalculationError, match="zu groß"):
            ergebnis("potenz", 10, exponent)

    def test_t46_primzahlen(self):
        primzahlen = rechne("primzahlen", 10, 30)
        assert primzahlen.result == "11, 13, 17, 19, 23, 29"
        assert primzahlen.value == 6

    @pytest.mark.parametrize(
        ("unten", "oben", "text"),
        [
            (Decimal("2.5"), Decimal("10.7"), "3, 5, 7"),
            (0, 2, "2"),
            (24, 28, "keine Primzahl"),
            (0, 1, "keine Primzahl"),
        ],
    )
    def test_primzahlen_zwischen_den_grenzen(self, unten, oben, text):
        assert rechne("primzahlen", unten, oben).result == text

    def test_l30_primzahlen_bis_eine_million(self):
        assert ergebnis("primzahlen", 0, 1_000_000) == 78498

    @pytest.mark.parametrize(
        ("unten", "oben"),
        [
            pytest.param(30, 10, id="Untergrenze über Obergrenze"),
            pytest.param(0, 1_000_001, id="über einer Million"),
            pytest.param(-1, 5, id="negativ"),
        ],
    )
    def test_ungueltige_grenzen(self, unten, oben):
        with pytest.raises(ValidationError):
            ergebnis("primzahlen", unten, oben)
