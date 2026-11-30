"""Kreditberechnung (/F300/–/F320/, Testfälle /T30/, /T31/)."""

from decimal import Decimal

import pytest

from branchenmodule import mod_credit
from grundrechner.mod_calcbase import ValidationError, to_decimal


def rechne(key, *werte, modus=None):
    funktion = mod_credit.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def ratenkredit(betrag, zinssatz, laufzeit):
    return rechne("ratenkredit_laufzeit", betrag, zinssatz, laufzeit)


def laufzeit_aus_rate(betrag, zinssatz, rate):
    return rechne("ratenkredit_rate", betrag, zinssatz, rate)


class CreditModuleTest:
    def test_t30_ratenkredit(self):
        assert einzelwerte(ratenkredit(12000, 10, 12)) == {
            "Rate": Decimal("1054.99"),
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    def test_t31_negativer_zinssatz(self):
        with pytest.raises(ValidationError, match="Zinssatz"):
            ratenkredit(12000, -5, 12)

    def test_ohne_zinsen_ist_die_rate_betrag_durch_laufzeit(self):
        ergebnis = ratenkredit(1200, 0, 12)
        assert ergebnis.value == 100
        assert ergebnis.result == "Rate 100,00 €; Zinsen gesamt 0,00 €"

    def test_schlussrate_gleicht_die_cent_rundung_aus(self):
        werte = einzelwerte(ratenkredit(1000, 0, 3))
        assert (werte["Rate"], werte["Schlussrate"]) == (Decimal("333.33"), Decimal("333.34"))

    def test_laufzeit_in_ganzen_monaten(self):
        with pytest.raises(ValidationError, match="Laufzeit"):
            ratenkredit(12000, 10, Decimal("12.5"))

    @pytest.mark.parametrize(
        ("werte", "grund"),
        [((1206, 0, 1200), "Cent"), ((1000, 1000, 1200), "zu groß")],
    )
    def test_keine_sinnvolle_rate(self, werte, grund):
        with pytest.raises(ValidationError, match=grund):
            ratenkredit(*werte)

    @pytest.mark.parametrize("funktion", ["ratenkredit_laufzeit", "ratenkredit_rate"])
    def test_pruefung_waehrend_der_eingabe_wartet_auf_alle_werte(self, funktion):
        pruefung = mod_credit.branch_module().function(funktion).check
        assert pruefung([Decimal(12000), Decimal(10)]) is None

    @pytest.mark.parametrize(
        ("laufzeit", "rueckzahlung", "zinsen"), [(12, 1120, 120), (6, 1060, 60)]
    )
    def test_einmalige_rueckzahlung(self, laufzeit, rueckzahlung, zinsen):
        ergebnis = rechne("einmalige_rueckzahlung", 1000, 12, laufzeit)
        assert einzelwerte(ergebnis) == {
            "Rückzahlungsbetrag": rueckzahlung,
            "Zinsen gesamt": zinsen,
        }

    def test_kreditbetrag_muss_positiv_sein(self):
        with pytest.raises(ValidationError, match="Kreditbetrag"):
            rechne("einmalige_rueckzahlung", 0, 12, 12)

    def test_t30_laufzeit_aus_der_rate(self):
        assert einzelwerte(laufzeit_aus_rate(12000, 10, Decimal("1054.99"))) == {
            "Laufzeit": 12,
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    @pytest.mark.parametrize(
        "werte", [(12000, 10, 12), (1000, 0, 3), (250000, Decimal("3.5"), 360), (999, 0, 7)]
    )
    def test_laufzeit_aus_rate_kehrt_den_ratenkredit_um(self, werte):
        betrag, zinssatz, laufzeit = werte
        rate = ratenkredit(betrag, zinssatz, laufzeit).value
        assert laufzeit_aus_rate(betrag, zinssatz, rate).value == laufzeit

    def test_ein_cent_weniger_rate_braucht_einen_monat_mehr(self):
        ergebnis = laufzeit_aus_rate(1000, 0, Decimal("333.32"))
        assert ergebnis.result == "Laufzeit 4 Monate; Schlussrate 0,04 €; Zinsen gesamt 0,00 €"

    def test_f320_schlussrate_wird_immer_genannt(self):
        ergebnis = laufzeit_aus_rate(1000, 0, 250)
        assert ergebnis.result == "Laufzeit 4 Monate; Schlussrate 250,00 €; Zinsen gesamt 0,00 €"

    def test_rate_muss_die_zinsen_des_ersten_monats_uebersteigen(self):
        with pytest.raises(ValidationError, match="Zinsen des ersten Monats"):
            laufzeit_aus_rate(12000, 10, 100)

    def test_rate_hoechstens_so_hoch_wie_der_kreditbetrag(self):
        assert laufzeit_aus_rate(1000, 0, 1000).value == 1
        with pytest.raises(ValidationError, match="höchstens 1000"):
            laufzeit_aus_rate(1000, 5, Decimal("1000.01"))

    def test_laufzeit_hoechstens_1200_monate(self):
        with pytest.raises(ValidationError, match="1200 Monate"):
            laufzeit_aus_rate(12000, 1, Decimal("10.5"))
