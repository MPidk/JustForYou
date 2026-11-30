"""Prozentrechnung (/F200/–/F250/, Testfälle /T20/–/T25/)."""

from decimal import Decimal

import pytest

from branchenmodule import mod_percent
from grundrechner.mod_calcbase import CalculationError, ValidationError, to_decimal


def rechne(key, *werte, modus=None):
    funktion = mod_percent.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


class PercentModuleTest:
    @pytest.mark.parametrize(
        ("funktion", "werte", "erwartet"),
        [
            pytest.param("prozent_dazu", (200, 19), 238, id="T20"),
            pytest.param("prozent_weg", (200, 15), 170, id="T21"),
            pytest.param("prozent_davon", (250, 12), 30, id="T22"),
            pytest.param("prozent_satz", (80, 20), 25, id="T23"),
        ],
    )
    def test_prozentrechnung(self, funktion, werte, erwartet):
        assert rechne(funktion, *werte).value == erwartet

    @pytest.mark.parametrize(
        ("funktion", "werte", "ergebnis"),
        [
            pytest.param("brutto_aus_netto", (100, 19), "119,00 €; MwSt 19,00 €", id="T24"),
            pytest.param("netto_aus_brutto", (119, 19), "100,00 €; MwSt 19,00 €", id="T25"),
        ],
    )
    def test_mehrwertsteuer(self, funktion, werte, ergebnis):
        assert rechne(funktion, *werte).result == ergebnis

    def test_prozent_dazu_nennt_auch_den_prozentwert(self):
        ergebnis = rechne("prozent_dazu", 200, 19)
        assert einzelwerte(ergebnis) == {"Vermehrter Grundwert": 238, "Prozentwert": 38}

    def test_m110_rechnet_exakt_mit_decimal(self):
        assert rechne("prozent_davon", Decimal("526.55"), 19).value == Decimal("100.045")

    def test_m110_ergebnis_hat_sechs_signifikante_stellen(self):
        assert rechne("prozent_satz", 3, 1).value == Decimal("33.3333")

    def test_mehrwertsteuer_auf_den_cent_genau_auch_bei_grossen_betraegen(self):
        ergebnis = rechne("brutto_aus_netto", Decimal("1234567.89"), 19)
        assert einzelwerte(ergebnis) == {
            "Bruttopreis": Decimal("1469135.79"),
            "MwSt": Decimal("234567.90"),
        }

    @pytest.mark.parametrize(
        ("funktion", "werte"),
        [
            pytest.param("prozent_dazu", (-1, 5), id="negativer Grundwert"),
            pytest.param("prozent_dazu", (100, -5), id="negativer Prozentsatz"),
            pytest.param("prozent_weg", (100, 101), id="mehr als 100 % weg"),
            pytest.param("prozent_satz", (0, 5), id="Grundwert 0"),
            pytest.param("brutto_aus_netto", (-100, 19), id="negativer Nettopreis"),
        ],
    )
    def test_ungueltige_eingaben(self, funktion, werte):
        with pytest.raises(ValidationError):
            rechne(funktion, *werte)

    def test_zu_grosses_ergebnis(self):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne("prozent_dazu", Decimal("1E308"), Decimal("1E10"))
