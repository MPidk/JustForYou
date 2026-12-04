from decimal import Decimal

import pytest

from branchenmodule import mod_percent
from grundrechner.mod_calcbase import CalculationError, ValidationError, to_decimal


def rechne(key, *werte):
    return mod_percent.branch_module().function(key).run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


class PercentModuleTest:
    @pytest.mark.parametrize("werte", [pytest.param((200, 19), id="T20 Pflichtenheft")])
    def test_prozent_dazu_should_add_percentage_to_base_value(self, werte):
        ergebnis = rechne("prozent_dazu", *werte)
        assert ergebnis.value == 238
        assert einzelwerte(ergebnis) == {"Vermehrter Grundwert": 238, "Prozentwert": 38}

    def test_prozent_dazu_throws_validation_error_when_rate_negative(self):
        with pytest.raises(ValidationError, match="ab 0"):
            rechne("prozent_dazu", 100, -5)

    def test_prozent_dazu_throws_calculation_error_when_result_too_large(self):
        with pytest.raises(CalculationError, match="zu groß"):
            rechne("prozent_dazu", Decimal("1E308"), Decimal("1E10"))

    @pytest.mark.parametrize("werte", [pytest.param((200, 15), id="T21 Pflichtenheft")])
    def test_prozent_weg_should_subtract_percentage_from_base_value(self, werte):
        ergebnis = rechne("prozent_weg", *werte)
        assert ergebnis.value == 170
        assert einzelwerte(ergebnis) == {"Verminderter Grundwert": 170, "Prozentwert": 30}

    def test_prozent_weg_should_allow_exactly_100_percent(self):
        assert rechne("prozent_weg", 200, 100).value == 0

    def test_prozent_weg_throws_validation_error_when_rate_above_100(self):
        with pytest.raises(ValidationError, match="von 0 bis 100 %"):
            rechne("prozent_weg", 100, 101)

    @pytest.mark.parametrize("werte", [pytest.param((250, 12), id="T22 Pflichtenheft")])
    def test_prozent_davon_should_return_percentage_value(self, werte):
        assert rechne("prozent_davon", *werte).value == 30

    def test_prozent_davon_should_compute_exactly_with_decimal(self):
        assert rechne("prozent_davon", Decimal("526.55"), 19).value == Decimal("100.045")

    @pytest.mark.parametrize("werte", [pytest.param((80, 20), id="T23 Pflichtenheft")])
    def test_prozent_satz_should_return_rate_in_percent(self, werte):
        ergebnis = rechne("prozent_satz", *werte)
        assert (ergebnis.value, ergebnis.result) == (25, "25 %")

    def test_prozent_satz_should_round_to_six_significant_digits(self):
        assert rechne("prozent_satz", 3, 1).value == Decimal("33.3333")

    def test_prozent_satz_throws_validation_error_when_base_value_zero(self):
        with pytest.raises(ValidationError, match="größer als 0"):
            rechne("prozent_satz", 0, 5)

    @pytest.mark.parametrize("werte", [pytest.param((100, 19), id="T24 Pflichtenheft")])
    def test_brutto_aus_netto_should_add_vat_to_net_price(self, werte):
        ergebnis = rechne("brutto_aus_netto", *werte)
        assert ergebnis.result == "119,00 €; MwSt 19,00 €"
        assert einzelwerte(ergebnis) == {"Bruttopreis": 119, "MwSt": 19}

    def test_brutto_aus_netto_should_round_vat_to_cents_for_large_amounts(self):
        ergebnis = rechne("brutto_aus_netto", Decimal("1234567.89"), 19)
        assert einzelwerte(ergebnis) == {
            "Bruttopreis": Decimal("1469135.79"),
            "MwSt": Decimal("234567.90"),
        }

    @pytest.mark.parametrize("werte", [pytest.param((119, 19), id="T25 Pflichtenheft")])
    def test_netto_aus_brutto_should_split_gross_price_into_net_and_vat(self, werte):
        ergebnis = rechne("netto_aus_brutto", *werte)
        assert ergebnis.result == "100,00 €; MwSt 19,00 €"
        assert einzelwerte(ergebnis) == {"Nettopreis": 100, "MwSt": 19}

    def test_netto_aus_brutto_should_round_net_price_to_cents(self):
        ergebnis = rechne("netto_aus_brutto", 100, 19)
        assert einzelwerte(ergebnis) == {"Nettopreis": Decimal("84.03"), "MwSt": Decimal("15.97")}
