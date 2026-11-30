from decimal import Decimal

import pytest

from branchenmodule import mod_grades
from branchenmodule.mod_grades import MODE_GRADES, MODE_POINTS
from grundrechner.mod_calcbase import ValidationError, to_decimal


def noten(*werte):
    funktion = mod_grades.branch_module().function("notenauswertung", MODE_GRADES)
    return funktion.run([to_decimal(wert) for wert in werte])


def punkte(*werte):
    funktion = mod_grades.branch_module().function("notenauswertung", MODE_POINTS)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


class GradesModuleTest:
    def test_functions_should_offer_grade_evaluation_in_both_modes(self):
        modul = mod_grades.branch_module()
        assert modul.modes == (MODE_GRADES, MODE_POINTS)
        for modus in (None, MODE_GRADES, MODE_POINTS):
            assert [f.key for f in modul.functions(modus)] == ["notenauswertung"]

    def test_functions_throws_value_error_when_mode_unknown(self):
        with pytest.raises(ValueError, match="Unbekannter Modus"):
            mod_grades.branch_module().functions("Prozent")

    def test_branch_name_should_be_notenrechner(self):
        assert mod_grades.branch_module().branch_name == "Notenrechner"

    @pytest.mark.parametrize("werte", [pytest.param((1, 2, 2, 3), id="T50")])
    def test_notenauswertung_should_return_count_average_and_recommendation(self, werte):
        ergebnis = noten(*werte)
        assert ergebnis.task == "Notenauswertung (Noten): 1; 2; 2; 3"
        assert ergebnis.result == "Anzahl 4; Durchschnitt 2,00; Empfehlung 2"
        assert einzelwerte(ergebnis) == {"Anzahl": 4, "Durchschnitt": 2, "Empfehlung": 2}

    @pytest.mark.parametrize(
        ("werte", "durchschnitt", "empfehlung"),
        [((2, 3), Decimal("2.50"), 3), ((1, 2, 2), Decimal("1.67"), 2), ((6,), 6, 6)],
    )
    def test_notenauswertung_should_round_average_half_up(self, werte, durchschnitt, empfehlung):
        ergebnis = einzelwerte(noten(*werte))
        assert (ergebnis["Durchschnitt"], ergebnis["Empfehlung"]) == (durchschnitt, empfehlung)

    @pytest.mark.parametrize(
        "werte",
        [
            pytest.param((1, 7), id="Note 7"),
            pytest.param((0,), id="Note 0"),
            pytest.param((Decimal("2.5"),), id="Note 2,5"),
        ],
    )
    def test_notenauswertung_throws_validation_error_when_grade_not_1_to_6(self, werte):
        with pytest.raises(ValidationError, match="Note:"):
            noten(*werte)

    def test_notenauswertung_throws_validation_error_when_no_grade_entered(self):
        with pytest.raises(ValidationError, match="fehlen"):
            noten()

    def test_notenauswertung_should_repeat_grade_input_as_list(self):
        funktion = mod_grades.branch_module().function("notenauswertung", MODE_GRADES)
        assert funktion.repeat_last and funktion.list_input
        assert funktion.parameter(5, []).name == "Note"

    def test_notenauswertung_should_convert_average_points_into_grade(self):
        ergebnis = punkte(10, 11, 12)
        assert ergebnis.task == "Notenauswertung (Punkte): 10; 11; 12"
        assert ergebnis.result == "Anzahl 3; Durchschnitt 11,00; Empfehlung 11 Punkte (Note 2)"
        assert einzelwerte(ergebnis) == {
            "Anzahl": 3,
            "Durchschnitt": 11,
            "Empfehlung": 11,
            "Note": None,
        }

    @pytest.mark.parametrize(
        ("werte", "note"),
        [((15,), "1+"), ((13,), "1-"), ((10, 11), "2"), ((8,), "3"), ((4,), "4-"), ((0,), "6")],
    )
    def test_notenauswertung_should_map_points_to_grade_with_tendency(self, werte, note):
        assert punkte(*werte).result.endswith(f"(Note {note})")

    def test_notenauswertung_throws_validation_error_when_points_above_15(self):
        with pytest.raises(ValidationError, match="Notenpunkte:"):
            punkte(16)
