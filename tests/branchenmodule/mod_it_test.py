"""Informationstechnik: Dateigrößen, Zahlensysteme, Datenmengen (/F600/–/F620/, /T60/, /T61/)."""

from decimal import Decimal

import pytest

from branchenmodule import mod_it
from branchenmodule.mod_it import DATA_UNITS, format_grouped, read_in_base
from grundrechner.mod_calcbase import ValidationError, to_decimal


def rechne(key, *werte, modus=None):
    funktion = mod_it.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def einzelwerte(ergebnis):
    return {item.label: item.value for item in ergebnis.items}


SYSTEME = [system[0] for system in mod_it.NUMBER_SYSTEMS]


def zahlensysteme(system, zahl):
    return rechne("zahlensysteme", SYSTEME.index(system), zahl)


def datenmenge(wert, einheit):
    return rechne("datenmengen", wert, DATA_UNITS.index(einheit))


def test_einlesen_nach_horner():
    assert read_in_base(762, 8) == 498
    with pytest.raises(ValidationError, match="Ziffer 9"):
        read_in_base(19, 8)


@pytest.mark.parametrize(
    ("zahl", "text"),
    [("999", "999"), ("1000", "1.000"), ("1234567.5", "1.234.570"), ("0.125", "0,125")],
)
def test_tausenderpunkte(zahl, text):
    assert format_grouped(Decimal(zahl)) == text


class ITModuleTest:
    def test_t60_zahlensysteme(self):
        assert zahlensysteme("Dezimal (10)", 10).result == "1010₂; 101₃; 12₈; 10₁₀"

    @pytest.mark.parametrize(
        ("system", "eingabe", "dezimal"),
        [
            ("Binär (2)", 1010, 10),
            ("Ternär (3)", 2102, 65),
            ("Oktal (8)", 777, 511),
            ("Binär (2)", 0, 0),
        ],
    )
    def test_zahl_aus_dem_quellsystem(self, system, eingabe, dezimal):
        assert zahlensysteme(system, eingabe).value == dezimal

    def test_ziffer_gibt_es_im_quellsystem_nicht(self):
        with pytest.raises(ValidationError, match="Ziffern 0, 1"):
            zahlensysteme("Binär (2)", 102)

    def test_t61_datenmengen(self):
        assert datenmenge(1, "MiB").result == "1.048.576 B; 1 MiB; 1,04858 MB"

    def test_datenmenge_in_jeder_einheit(self):
        werte = einzelwerte(datenmenge(1, "TB"))
        assert werte["Byte"] == 10**12
        assert werte["Gigabyte"] == 1000
        assert werte["Gibibyte"] == Decimal("931.323")
        assert werte["Bit"] == 8 * 10**12

    def test_acht_bit_sind_ein_byte(self):
        assert datenmenge(8, "b").value == 1

    def test_negative_datenmenge(self):
        with pytest.raises(ValidationError):
            datenmenge(-1, "B")

    def test_bilddateigroesse(self):
        ergebnis = rechne("bilddateigroesse", 24, 1920, 1080)
        assert ergebnis.result == "6.220.800 B; 5,93262 MiB; 6,2208 MB"

    def test_videodateigroesse(self):
        ergebnis = rechne("videodateigroesse", 24, 1920, 1080, 25, 10)
        assert ergebnis.result == "1.555.200.000 B; 1,44839 GiB; 1,5552 GB"

    def test_video_braucht_eine_bildrate(self):
        with pytest.raises(ValidationError, match="Bildrate"):
            rechne("videodateigroesse", 24, 1920, 1080, 0, 10)
