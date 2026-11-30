from decimal import Decimal

import pytest

from eingabemodul.input_values import format_value, list_entries, parameter_title, parse_number
from grundrechner.mod_calcbase import ParameterDef, ValidationError, encode_code


def keine_suche(_text, _timeout):
    return ()


@pytest.mark.parametrize(
    ("text", "zahl"),
    [
        ("0,1", "0.1"),
        ("526,55", "526.55"),
        ("1.5", "1.5"),
        ("-3", "-3"),
        ("−3", "-3"),
        (",5", "0.5"),
        (" 7 ", "7"),
        ("1,5E+20", "1.5E+20"),
        ("2e-3", "0.002"),
    ],
)
def test_parse_number_should_read_comma_or_point_as_decimal_separator(text, zahl):
    assert parse_number(text) == Decimal(zahl)


def test_parse_number_throws_validation_error_when_text_empty():
    with pytest.raises(ValidationError, match="Bitte einen Wert eingeben"):
        parse_number("   ")


@pytest.mark.parametrize("text", ["1,2,3", "abc", "--1", "1-"])
def test_parse_number_throws_validation_error_when_text_is_no_number(text):
    with pytest.raises(ValidationError, match="keine gültige Zahl"):
        parse_number(text)


def test_list_entries_should_split_at_comma_semicolon_and_space_with_position():
    assert list_entries("1, 2;3  4") == [(0, "1"), (3, "2"), (5, "3"), (8, "4")]


def test_list_entries_should_ignore_text_of_separators_only():
    assert list_entries(" , ") == []


def test_parameter_title_should_append_unit_in_brackets():
    assert parameter_title(ParameterDef("Zinssatz", unit="%")) == "Zinssatz (%)"


def test_parameter_title_should_be_name_without_unit():
    assert parameter_title(ParameterDef("Basis")) == "Basis"


def test_format_value_should_show_number_with_unit():
    assert format_value(ParameterDef("Betrag", unit="€"), Decimal("12.5")) == "12,5 €"


def test_format_value_should_show_number_without_unit():
    assert format_value(ParameterDef("Basis"), Decimal(-2)) == "-2"


def test_format_value_should_show_text_of_chosen_entry():
    einheit = ParameterDef("Einheit", choices=("B", "KiB"))
    assert format_value(einheit, Decimal(1)) == "KiB"


def test_format_value_should_show_number_when_choice_index_unknown():
    einheit = ParameterDef("Einheit", choices=("B", "KiB"))
    assert format_value(einheit, Decimal(5)) == "5"


def test_format_value_should_show_code_of_search_hit():
    aktie = ParameterDef("Aktie", search=keine_suche)
    assert format_value(aktie, encode_code("SAP.DE")) == "SAP.DE"


def test_format_value_should_show_number_when_search_value_is_no_code():
    aktie = ParameterDef("Aktie", search=keine_suche)
    assert format_value(aktie, Decimal("1.5")) == "1,5"
