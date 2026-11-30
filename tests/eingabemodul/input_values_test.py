"""Zahleneingabe mit deutschem Dezimalkomma (/F130/, /M110/)."""

from decimal import Decimal

import pytest

from eingabemodul.input_values import list_entries, parse_number
from grundrechner.mod_calcbase import ValidationError


@pytest.mark.parametrize(
    ("text", "zahl"),
    [
        ("0,1", "0.1"),
        ("526,55", "526.55"),
        ("1.5", "1.5"),
        ("-3", "-3"),
        (",5", "0.5"),
        ("1,5E+20", "1.5E+20"),
    ],
)
def test_zahl_mit_komma_oder_punkt(text, zahl):
    assert parse_number(text) == Decimal(zahl)


@pytest.mark.parametrize("text", ["", "1,2,3", "abc", "--1", "1-"])
def test_keine_gueltige_zahl(text):
    with pytest.raises(ValidationError):
        parse_number(text)


def test_liste_wird_an_komma_semikolon_und_leerzeichen_getrennt():
    assert [eintrag for _position, eintrag in list_entries("1, 2;3  4")] == ["1", "2", "3", "4"]
    assert list_entries(" , ") == []
