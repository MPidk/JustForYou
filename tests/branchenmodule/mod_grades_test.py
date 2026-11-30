"""Schule: Notenauswertung mit Noten 1–6 oder Notenpunkten 0–15 (/F500/, Testfall /T50/)."""

from decimal import Decimal

import pytest

from branchenmodule import mod_grades
from branchenmodule.mod_grades import MODE_GRADES, MODE_POINTS
from grundrechner.mod_calcbase import ValidationError, to_decimal


def rechne(key, *werte, modus=None):
    funktion = mod_grades.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def noten(*werte):
    return rechne("notenauswertung", *werte, modus=MODE_GRADES)


def punkte(*werte):
    return rechne("notenauswertung", *werte, modus=MODE_POINTS)


class GradesModuleTest:
    def test_t50_notenauswertung(self):
        assert noten(1, 2, 2, 3).result == "Anzahl 4; Durchschnitt 2,00; Empfehlung 2"

    @pytest.mark.parametrize(
        ("werte", "durchschnitt", "empfehlung"),
        [((2, 3), Decimal("2.50"), 3), ((1, 2, 2), Decimal("1.67"), 2)],
    )
    def test_empfehlung_ist_kaufmaennisch_gerundet(self, werte, durchschnitt, empfehlung):
        ergebnis = einzelwerte(noten(*werte))
        assert (ergebnis["Durchschnitt"], ergebnis["Empfehlung"]) == (durchschnitt, empfehlung)

    def test_notenpunkte(self):
        assert punkte(10, 11, 12).result == (
            "Anzahl 3; Durchschnitt 11,00; Empfehlung 11 Punkte (Note 2)"
        )

    @pytest.mark.parametrize(
        ("werte", "note"), [((15,), "1+"), ((10, 11), "2"), ((8,), "3"), ((0,), "6")]
    )
    def test_punkte_ergeben_note_mit_tendenz(self, werte, note):
        assert punkte(*werte).result.endswith(f"(Note {note})")

    @pytest.mark.parametrize(
        ("auswertung", "werte"),
        [
            pytest.param(noten, (1, 7), id="Note 7"),
            pytest.param(noten, (0,), id="Note 0"),
            pytest.param(noten, (Decimal("2.5"),), id="Note 2,5"),
            pytest.param(punkte, (16,), id="16 Punkte"),
        ],
    )
    def test_ungueltige_noten(self, auswertung, werte):
        with pytest.raises(ValidationError):
            auswertung(*werte)

    def test_ohne_noten_keine_auswertung(self):
        with pytest.raises(ValidationError, match="fehlen"):
            noten()

    def test_unbekannter_modus(self):
        with pytest.raises(ValueError, match="Modus"):
            mod_grades.branch_module().functions("Prozent")
