from decimal import Decimal

import pytest

from branchenmodule import mod_it
from branchenmodule.mod_it import (
    DATA_UNITS,
    NUMBER_SYSTEMS,
    digits_in_base,
    format_grouped,
    read_in_base,
)
from grundrechner.mod_calcbase import ValidationError, to_decimal

SYSTEME = [system[0] for system in NUMBER_SYSTEMS]


def rechne(key, *werte):
    return mod_it.branch_module().function(key).run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


def zahlensysteme(system, zahl):
    return rechne("zahlensysteme", SYSTEME.index(system), zahl)


def datenmenge(wert, einheit):
    return rechne("datenmengen", wert, DATA_UNITS.index(einheit))


@pytest.mark.parametrize(("zahl", "text"), [("1000", "1.000"), ("1234567.5", "1.234.570")])
def test_format_grouped_should_insert_thousands_separators(zahl, text):
    assert format_grouped(Decimal(zahl)) == text


@pytest.mark.parametrize(("zahl", "basis", "ziffern"), [(10, 2, [1, 0, 1, 0]), (0, 8, [0])])
def test_digits_in_base_should_return_digits_by_repeated_division(zahl, basis, ziffern):
    assert digits_in_base(zahl, basis) == ziffern


def test_read_in_base_should_read_typed_digits_with_horner_scheme():
    assert read_in_base(762, 8) == 498


def test_read_in_base_throws_validation_error_when_digit_not_in_base():
    with pytest.raises(ValidationError, match="Ziffer 9"):
        read_in_base(19, 8)


class ITModuleTest:
    def test_bilddateigroesse_should_multiply_depth_and_pixels_divided_by_eight(self):
        ergebnis = rechne("bilddateigroesse", 24, 1920, 1080)
        assert ergebnis.result == "6.220.800 B; 5,93262 MiB; 6,2208 MB"
        assert einzelwerte(ergebnis) == {
            "Byte": 6220800,
            "Binärpräfix": Decimal("5.93262"),
            "Dezimalpräfix": Decimal("6.2208"),
        }

    def test_videodateigroesse_should_multiply_image_size_by_frame_rate_and_duration(self):
        ergebnis = rechne("videodateigroesse", 24, 1920, 1080, 25, 10)
        assert ergebnis.result == "1.555.200.000 B; 1,44839 GiB; 1,5552 GB"

    def test_videodateigroesse_throws_validation_error_when_frame_rate_zero(self):
        with pytest.raises(ValidationError, match="Bildrate"):
            rechne("videodateigroesse", 24, 1920, 1080, 0, 10)

    @pytest.mark.parametrize("werte", [pytest.param(("Dezimal (10)", 10), id="T60 Pflichtenheft")])
    def test_zahlensysteme_should_convert_into_all_number_systems(self, werte):
        assert zahlensysteme(*werte).result == "1010₂; 101₃; 12₈; 10₁₀"

    @pytest.mark.parametrize(
        ("system", "eingabe", "dezimal"), [("Ternär (3)", 2102, 65), ("Oktal (8)", 777, 511)]
    )
    def test_zahlensysteme_should_read_number_in_source_system(self, system, eingabe, dezimal):
        assert zahlensysteme(system, eingabe).value == dezimal

    def test_zahlensysteme_throws_validation_error_when_digit_not_in_source_system(self):
        with pytest.raises(ValidationError, match="Ziffern 0, 1"):
            zahlensysteme("Binär (2)", 102)

    @pytest.mark.parametrize("werte", [pytest.param((1, "MiB"), id="T61 Pflichtenheft")])
    def test_datenmengen_should_show_bytes_with_binary_and_decimal_prefix(self, werte):
        assert datenmenge(*werte).result == "1.048.576 B; 1 MiB; 1,04858 MB"

    def test_datenmengen_should_list_amount_in_every_unit(self):
        werte = einzelwerte(datenmenge(1, "TB"))
        assert werte["Byte"] == 10**12
        assert werte["Gigabyte"] == 1000
        assert werte["Gibibyte"] == Decimal("931.323")
        assert werte["Tebibyte"] == Decimal("0.909495")
        assert werte["Bit"] == 8 * 10**12

    def test_datenmengen_should_count_eight_bit_as_one_byte(self):
        assert datenmenge(8, "b").value == 1

    def test_datenmengen_throws_validation_error_when_amount_negative(self):
        with pytest.raises(ValidationError, match="Wert"):
            datenmenge(-1, "B")
