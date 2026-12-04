from decimal import Decimal

import pytest

from branchenmodule import mod_credit
from grundrechner.mod_calcbase import ValidationError, to_decimal


def rechne(key, *werte):
    ergebnis = mod_credit.branch_module().function(key).run([to_decimal(wert) for wert in werte])
    return {item.label: item.value for item in ergebnis.items}


def einmalige_rueckzahlung(betrag, zinssatz, laufzeit):
    return rechne("einmalige_rueckzahlung", betrag, zinssatz, laufzeit)


def ratenkredit_laufzeit(betrag, zinssatz, laufzeit):
    return rechne("ratenkredit_laufzeit", betrag, zinssatz, laufzeit)


def ratenkredit_rate(betrag, zinssatz, rate):
    return rechne("ratenkredit_rate", betrag, zinssatz, rate)


class CreditModuleTest:
    @pytest.mark.parametrize(
        ("laufzeit", "rueckzahlung", "zinsen"), [(12, 1120, 120), (6, 1060, 60)]
    )
    def test_einmalige_rueckzahlung_should_add_interest_pro_rata_to_term(
        self, laufzeit, rueckzahlung, zinsen
    ):
        ergebnis = einmalige_rueckzahlung(betrag=1000, zinssatz=12, laufzeit=laufzeit)

        assert ergebnis == {"Rückzahlungsbetrag": rueckzahlung, "Zinsen gesamt": zinsen}

    def test_einmalige_rueckzahlung_throws_validation_error_when_amount_not_positive(self):
        with pytest.raises(ValidationError, match="Kreditbetrag"):
            einmalige_rueckzahlung(betrag=0, zinssatz=12, laufzeit=12)

    @pytest.mark.parametrize(
        ("betrag", "zinssatz", "laufzeit"), [pytest.param(12000, 10, 12, id="T30 Pflichtenheft")]
    )
    def test_ratenkredit_laufzeit_should_return_annuity_final_rate_and_interest(
        self, betrag, zinssatz, laufzeit
    ):
        assert ratenkredit_laufzeit(betrag, zinssatz, laufzeit) == {
            "Rate": Decimal("1054.99"),
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    def test_ratenkredit_laufzeit_should_divide_amount_evenly_without_interest(self):
        ergebnis = ratenkredit_laufzeit(betrag=1200, zinssatz=0, laufzeit=12)

        assert ergebnis == {"Rate": 100, "Schlussrate": 100, "Zinsen gesamt": 0}

    def test_ratenkredit_laufzeit_should_balance_cent_rounding_in_final_rate(self):
        ergebnis = ratenkredit_laufzeit(betrag=1000, zinssatz=0, laufzeit=3)

        assert ergebnis == {
            "Rate": Decimal("333.33"),
            "Schlussrate": Decimal("333.34"),
            "Zinsen gesamt": 0,
        }

    @pytest.mark.parametrize(
        ("betrag", "zinssatz", "laufzeit"), [pytest.param(12000, -5, 12, id="T31 Pflichtenheft")]
    )
    def test_ratenkredit_laufzeit_throws_validation_error_when_interest_negative(
        self, betrag, zinssatz, laufzeit
    ):
        with pytest.raises(ValidationError, match="Zinssatz"):
            ratenkredit_laufzeit(betrag, zinssatz, laufzeit)

    def test_ratenkredit_laufzeit_throws_validation_error_when_term_not_whole_months(self):
        with pytest.raises(ValidationError, match="Laufzeit"):
            ratenkredit_laufzeit(betrag=12000, zinssatz=10, laufzeit=Decimal("12.5"))

    def test_ratenkredit_laufzeit_throws_validation_error_when_no_rate_in_whole_cents(self):
        with pytest.raises(ValidationError, match="ganzen Cent"):
            ratenkredit_laufzeit(betrag=1206, zinssatz=0, laufzeit=1200)

    def test_ratenkredit_laufzeit_throws_validation_error_when_final_rate_too_large(self):
        with pytest.raises(ValidationError, match="Schlussrate zu groß"):
            ratenkredit_laufzeit(betrag=1000, zinssatz=1000, laufzeit=1200)

    @pytest.mark.parametrize(
        ("betrag", "zinssatz", "rate"),
        [pytest.param(12000, 10, Decimal("1054.99"), id="T30 Pflichtenheft")],
    )
    def test_ratenkredit_rate_should_return_term_final_rate_and_interest(
        self, betrag, zinssatz, rate
    ):
        assert ratenkredit_rate(betrag, zinssatz, rate) == {
            "Laufzeit": 12,
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    def test_ratenkredit_rate_should_reverse_ratenkredit_laufzeit(self):
        rate = ratenkredit_laufzeit(betrag=250000, zinssatz=Decimal("3.5"), laufzeit=360)["Rate"]

        ergebnis = ratenkredit_rate(betrag=250000, zinssatz=Decimal("3.5"), rate=rate)

        assert ergebnis["Laufzeit"] == 360

    def test_ratenkredit_rate_should_need_one_more_month_for_one_cent_less(self):
        ergebnis = ratenkredit_rate(betrag=1000, zinssatz=0, rate=Decimal("333.32"))

        assert ergebnis == {"Laufzeit": 4, "Schlussrate": Decimal("0.04"), "Zinsen gesamt": 0}

    def test_ratenkredit_rate_should_repay_in_one_month_when_rate_equals_amount(self):
        assert ratenkredit_rate(betrag=1000, zinssatz=0, rate=1000)["Laufzeit"] == 1

    def test_ratenkredit_rate_throws_validation_error_when_rate_above_amount(self):
        with pytest.raises(ValidationError, match="höchstens 1000"):
            ratenkredit_rate(betrag=1000, zinssatz=5, rate=Decimal("1000.01"))

    def test_ratenkredit_rate_throws_validation_error_when_rate_not_above_first_interest(self):
        with pytest.raises(ValidationError, match="Zinsen des ersten Monats"):
            ratenkredit_rate(betrag=12000, zinssatz=10, rate=100)

    def test_ratenkredit_rate_throws_validation_error_when_term_above_1200_months(self):
        with pytest.raises(ValidationError, match="1200 Monate"):
            ratenkredit_rate(betrag=12000, zinssatz=1, rate=Decimal("10.5"))
