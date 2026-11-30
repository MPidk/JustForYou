from decimal import Decimal

import pytest

from branchenmodule import mod_credit
from grundrechner.mod_calcbase import ValidationError, to_decimal


def funktion(key):
    return mod_credit.branch_module().function(key)


def rechne(key, *werte):
    return funktion(key).run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def ratenkredit_laufzeit(betrag, zinssatz, laufzeit):
    return rechne("ratenkredit_laufzeit", betrag, zinssatz, laufzeit)


def ratenkredit_rate(betrag, zinssatz, rate):
    return rechne("ratenkredit_rate", betrag, zinssatz, rate)


class CreditModuleTest:
    def test_functions_should_offer_one_time_repayment_and_two_installment_loans(self):
        keys = [f.key for f in mod_credit.branch_module().functions()]
        assert keys == ["einmalige_rueckzahlung", "ratenkredit_laufzeit", "ratenkredit_rate"]

    def test_branch_name_should_be_kreditrechner(self):
        assert mod_credit.branch_module().branch_name == "Kreditrechner"

    @pytest.mark.parametrize(
        ("laufzeit", "rueckzahlung", "zinsen"), [(12, 1120, 120), (6, 1060, 60)]
    )
    def test_einmalige_rueckzahlung_should_add_interest_pro_rata_to_term(
        self, laufzeit, rueckzahlung, zinsen
    ):
        ergebnis = rechne("einmalige_rueckzahlung", 1000, 12, laufzeit)
        erwartet = {"Rückzahlungsbetrag": rueckzahlung, "Zinsen gesamt": zinsen}
        assert einzelwerte(ergebnis) == erwartet

    def test_einmalige_rueckzahlung_should_describe_task_and_result(self):
        ergebnis = rechne("einmalige_rueckzahlung", 1000, 12, 1)
        assert ergebnis.task == "Einmalige Rückzahlung: 1000 €, Zinsen 12 %, Laufzeit 1 Monat"
        assert ergebnis.result == "Rückzahlungsbetrag 1010,00 €; Zinsen gesamt 10,00 €"

    def test_einmalige_rueckzahlung_throws_validation_error_when_amount_not_positive(self):
        with pytest.raises(ValidationError, match="Kreditbetrag"):
            rechne("einmalige_rueckzahlung", 0, 12, 12)

    @pytest.mark.parametrize("werte", [pytest.param((12000, 10, 12), id="T30")])
    def test_ratenkredit_laufzeit_should_return_annuity_final_rate_and_interest(self, werte):
        assert einzelwerte(ratenkredit_laufzeit(*werte)) == {
            "Rate": Decimal("1054.99"),
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    def test_ratenkredit_laufzeit_should_name_final_rate_only_when_it_differs(self):
        ergebnis = ratenkredit_laufzeit(12000, 10, 12)
        assert ergebnis.task == "Ratenkredit: 12000 €, Zinsen 10 %, Laufzeit 12 Monate"
        assert ergebnis.result == "Rate 1054,99 €; Schlussrate 1055,00 €; Zinsen gesamt 659,89 €"

    def test_ratenkredit_laufzeit_should_divide_amount_evenly_without_interest(self):
        ergebnis = ratenkredit_laufzeit(1200, 0, 12)
        assert ergebnis.value == 100
        assert ergebnis.result == "Rate 100,00 €; Zinsen gesamt 0,00 €"

    def test_ratenkredit_laufzeit_should_balance_cent_rounding_in_final_rate(self):
        werte = einzelwerte(ratenkredit_laufzeit(1000, 0, 3))
        assert (werte["Rate"], werte["Schlussrate"]) == (Decimal("333.33"), Decimal("333.34"))

    @pytest.mark.parametrize("werte", [pytest.param((12000, -5, 12), id="T31")])
    def test_ratenkredit_laufzeit_throws_validation_error_when_interest_negative(self, werte):
        with pytest.raises(ValidationError, match="Zinssatz"):
            ratenkredit_laufzeit(*werte)

    def test_ratenkredit_laufzeit_throws_validation_error_when_term_not_whole_months(self):
        with pytest.raises(ValidationError, match="Laufzeit"):
            ratenkredit_laufzeit(12000, 10, Decimal("12.5"))

    def test_ratenkredit_laufzeit_throws_validation_error_when_no_rate_in_whole_cents(self):
        with pytest.raises(ValidationError, match="ganzen Cent"):
            ratenkredit_laufzeit(1206, 0, 1200)

    def test_ratenkredit_laufzeit_throws_validation_error_when_final_rate_too_large(self):
        with pytest.raises(ValidationError, match="Schlussrate zu groß"):
            ratenkredit_laufzeit(1000, 1000, 1200)

    def test_ratenkredit_laufzeit_check_should_wait_until_all_values_entered(self):
        assert funktion("ratenkredit_laufzeit").check([Decimal(12000), Decimal(10)]) is None

    def test_ratenkredit_laufzeit_check_throws_validation_error_when_term_below_one_month(self):
        with pytest.raises(ValidationError, match="mindestens 1 Monat"):
            funktion("ratenkredit_laufzeit").check([Decimal(12000), Decimal(10), Decimal(0)])

    @pytest.mark.parametrize("werte", [pytest.param((12000, 10, Decimal("1054.99")), id="T30")])
    def test_ratenkredit_rate_should_return_term_final_rate_and_interest(self, werte):
        assert einzelwerte(ratenkredit_rate(*werte)) == {
            "Laufzeit": 12,
            "Schlussrate": Decimal("1055.00"),
            "Zinsen gesamt": Decimal("659.89"),
        }

    @pytest.mark.parametrize(
        "werte", [(12000, 10, 12), (1000, 0, 3), (250000, Decimal("3.5"), 360), (999, 0, 7)]
    )
    def test_ratenkredit_rate_should_reverse_ratenkredit_laufzeit(self, werte):
        betrag, zinssatz, laufzeit = werte
        rate = ratenkredit_laufzeit(betrag, zinssatz, laufzeit).value
        assert ratenkredit_rate(betrag, zinssatz, rate).value == laufzeit

    def test_ratenkredit_rate_should_need_one_more_month_for_one_cent_less(self):
        ergebnis = ratenkredit_rate(1000, 0, Decimal("333.32"))
        assert ergebnis.result == "Laufzeit 4 Monate; Schlussrate 0,04 €; Zinsen gesamt 0,00 €"

    def test_ratenkredit_rate_should_always_name_final_rate(self):
        ergebnis = ratenkredit_rate(1000, 0, 250)
        assert ergebnis.task == "Ratenkredit: 1000 €, Zinsen 0 %, Rate 250 €"
        assert ergebnis.result == "Laufzeit 4 Monate; Schlussrate 250,00 €; Zinsen gesamt 0,00 €"

    def test_ratenkredit_rate_should_repay_in_one_month_when_rate_equals_amount(self):
        ergebnis = ratenkredit_rate(1000, 0, 1000)
        assert ergebnis.value == 1
        assert ergebnis.result.startswith("Laufzeit 1 Monat;")

    def test_ratenkredit_rate_throws_validation_error_when_rate_above_amount(self):
        with pytest.raises(ValidationError, match="höchstens 1000"):
            ratenkredit_rate(1000, 5, Decimal("1000.01"))

    def test_ratenkredit_rate_check_throws_validation_error_when_rate_above_amount(self):
        werte = [Decimal(1000), Decimal(5), Decimal("1000.01")]
        with pytest.raises(ValidationError, match="nicht höher als der Kreditbetrag"):
            funktion("ratenkredit_rate").check(werte)

    def test_ratenkredit_rate_throws_validation_error_when_rate_not_above_first_interest(self):
        with pytest.raises(ValidationError, match="Zinsen des ersten Monats"):
            ratenkredit_rate(12000, 10, 100)

    def test_ratenkredit_rate_throws_validation_error_when_term_above_1200_months(self):
        with pytest.raises(ValidationError, match="1200 Monate"):
            ratenkredit_rate(12000, 1, Decimal("10.5"))

    def test_ratenkredit_rate_check_should_wait_until_all_values_entered(self):
        assert funktion("ratenkredit_rate").check([Decimal(12000), Decimal(10)]) is None
