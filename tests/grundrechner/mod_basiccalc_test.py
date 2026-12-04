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
            pytest.param("2 + 4 × 2,6 − 2 × (0,5 − 2)", Decimal("15.4"), id="T10 Pflichtenheft"),
            pytest.param("1 ÷ 3", Decimal("0.333333"), id="T11 Pflichtenheft"),
            pytest.param("10-2-3", 5, id="von links nach rechts"),
            pytest.param("2*-3", -6, id="Vorzeichen nach Operator"),
            pytest.param("3÷1/8", 24, id="Bruch als eine Zahl"),
            pytest.param("0,1 + 0,2", Decimal("0.3"), id="exakt mit Decimal"),
            pytest.param("(" * 50 + "1+1" + ")" * 50, 2, id="50 Klammerebenen"),
        ],
    )
    def test_calculate_should_compute_expression_correctly(self, ausdruck, erwartet):
        assert rechne(ausdruck) == erwartet

    @pytest.mark.parametrize(
        ("ausdruck", "meldung"),
        [
            pytest.param("(2 + 3", "Klammer fehlt", id="T13 Pflichtenheft"),
            pytest.param("2++3", "Operatorfolge", id="zwei Operatoren"),
            pytest.param("", "nicht leer", id="leer"),
            pytest.param("√25", "Mathematische Funktionen", id="Wurzel nicht erlaubt"),
        ],
    )
    def test_calculate_throws_validation_error_when_expression_invalid(self, ausdruck, meldung):
        with pytest.raises(ValidationError, match=meldung):
            rechne(ausdruck)

    @pytest.mark.parametrize(
        ("ausdruck", "meldung"),
        [
            pytest.param("5 ÷ 0", "Division durch 0", id="T12 Pflichtenheft"),
            pytest.param("9" * 300 + "×" + "9" * 300, "zu groß", id="Überlauf"),
        ],
    )
    def test_calculate_throws_calculation_error_when_result_impossible(self, ausdruck, meldung):
        with pytest.raises(CalculationError, match=meldung):
            rechne(ausdruck)

    def test_validate_should_return_false_instead_of_raising(self):
        assert BasicCalculator().validate("5 ÷ 0") is False
