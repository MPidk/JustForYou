"""Grundrechner: Ausdrücke auswerten (/F170/–/F195/, Testfälle /T10/–/T13/)."""

from decimal import Decimal

import pytest

from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import CalculationError, ValidationError


def rechne(ausdruck):
    return BasicCalculator().calculate(ausdruck)


class BasicCalculatorTest:
    def test_t10_gemischter_ausdruck(self):
        assert rechne("2 + 4 × 2,6 − 2 × (0,5 − 2)") == Decimal("15.4")

    def test_t11_ergebnis_hat_sechs_signifikante_stellen(self):
        assert rechne("1 ÷ 3") == Decimal("0.333333")

    @pytest.mark.parametrize("ausdruck", ["5 ÷ 0", "1/0"])
    def test_t12_division_durch_null(self, ausdruck):
        with pytest.raises(CalculationError, match="Division durch 0"):
            rechne(ausdruck)

    @pytest.mark.parametrize("ausdruck", ["(2 + 3", "2 + 3)"])
    def test_t13_fehlende_klammer(self, ausdruck):
        with pytest.raises(ValidationError, match="Klammer fehlt"):
            rechne(ausdruck)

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
    def test_punkt_vor_strich_und_von_links_nach_rechts(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [("-3+5", 2), ("+4", 4), ("2*-3", -6), ("2--3", 5), ("-(2+3)", -5), ("−(−2)", 2)],
    )
    def test_vorzeichen(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    def test_klammern_ueber_viele_ebenen(self):
        assert rechne("(" * 50 + "1+1" + ")" * 50) == 2

    @pytest.mark.parametrize(
        ("ausdruck", "erwartet"),
        [("1/2+1/2", 1), ("3÷1/8", 24), ("−1/8", Decimal("-0.125")), ("1/2.5", Decimal("0.4"))],
    )
    def test_bruch_gilt_als_eine_zahl(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    def test_rechnet_exakt_ohne_binaere_rundungsfehler(self):
        assert rechne("0,1 + 0,2") == Decimal("0.3")

    @pytest.mark.parametrize(
        "ausdruck",
        ["2++3", "2*/3", "2---3", "()", "2(3)", "(2)3", "2+", "2 3", "1,2,3", "a+1", "*2", "   "],
    )
    def test_ungueltige_ausdruecke(self, ausdruck):
        assert BasicCalculator().validate(ausdruck) is False
        with pytest.raises(ValidationError):
            rechne(ausdruck)

    @pytest.mark.parametrize("ausdruck", ["√25", "5!", "2^3"])
    def test_a20_wissenschaftliche_funktionen_sind_nicht_erlaubt(self, ausdruck):
        with pytest.raises(ValidationError, match="nicht erlaubt"):
            rechne(ausdruck)

    @pytest.mark.parametrize("ausdruck", ["9" * 300 + "×" + "9" * 300, "1" + "0" * 400 + "*2"])
    def test_zu_grosses_ergebnis(self, ausdruck):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne(ausdruck)

    def test_gueltiger_ausdruck(self):
        assert BasicCalculator().validate("1+1") is True
