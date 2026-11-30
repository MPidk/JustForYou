import re
from decimal import Decimal

import pytest

from grundrechner.mod_calcbase import (
    CODE_MAX_LENGTH,
    MAX_VALUE,
    BranchFunction,
    BranchModule,
    CalculationError,
    CalculatorError,
    FunctionResult,
    ParameterDef,
    ValidationError,
    decode_code,
    encode_code,
    format_cents,
    format_euro,
    format_number,
    format_plain,
    is_representable,
    round_cents,
    round_significant,
    to_decimal,
)
from modulregister.registry import all_branch_modules


def keine_suche(_text, _timeout):
    return ()


def summe(werte):
    return FunctionResult("Summe", "", sum(werte, Decimal(0)))


def summenfunktion(**optionen):
    parameter = (ParameterDef("a", minimum=0), ParameterDef("b", minimum=0))
    return BranchFunction("summe", "Summe", "", "", parameter, summe, **optionen)


def echte_funktionen():
    gefunden = []
    for modul in all_branch_modules().values():
        for modus in modul.modes or (None,):
            for funktion in modul.functions(modus):
                name = f"{funktion.key} ({modus})" if modus else funktion.key
                gefunden.append(pytest.param(funktion, id=name))
    return gefunden


ECHTE_FUNKTIONEN = echte_funktionen()
MIT_BEISPIEL = [param for param in ECHTE_FUNKTIONEN if param.values[0].example is not None]


def test_to_decimal_should_keep_decimal_unchanged():
    wert = Decimal("1.10")
    assert to_decimal(wert) is wert


def test_to_decimal_should_convert_float_via_shortest_representation():
    assert to_decimal(0.1) == Decimal("0.1")


def test_to_decimal_should_convert_int_exactly():
    assert to_decimal(10**20) == Decimal("100000000000000000000")


@pytest.mark.parametrize("wert", [Decimal(0), Decimal("-1.5"), MAX_VALUE, -MAX_VALUE])
def test_is_representable_should_accept_finite_values_up_to_float_maximum(wert):
    assert is_representable(wert)


@pytest.mark.parametrize(
    "wert", [Decimal("Infinity"), Decimal("-Infinity"), Decimal("NaN"), MAX_VALUE * 10]
)
def test_is_representable_should_reject_infinite_and_too_large_values(wert):
    assert not is_representable(wert)


@pytest.mark.parametrize(
    ("zahl", "gerundet"),
    [
        pytest.param("0.3333333", "0.333333", id="T11"),
        ("1.414215", "1.41422"),
        ("-1.414215", "-1.41422"),
        ("1234567", "1.23457E+6"),
        ("0", "0"),
    ],
)
def test_round_significant_should_round_half_up_to_six_significant_digits(zahl, gerundet):
    assert round_significant(Decimal(zahl)) == Decimal(gerundet)


def test_round_significant_should_use_given_number_of_digits():
    assert round_significant(Decimal("3.14159"), 3) == Decimal("3.14")


@pytest.mark.parametrize(
    ("betrag", "gerundet"), [("1.005", "1.01"), ("1.004", "1.00"), ("-1.005", "-1.01")]
)
def test_round_cents_should_round_half_up_to_cents(betrag, gerundet):
    assert round_cents(Decimal(betrag)) == Decimal(gerundet)


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        ("15.4", "15,4"),
        ("-3", "-3"),
        ("0", "0"),
        ("1234570", "1234570"),
        ("999999999999999", "999999999999999"),
        ("1E+15", "1E+15"),
        ("7.25742E+306", "7,25742E+306"),
        ("-7.25742E+306", "-7,25742E+306"),
        ("0.000000001", "0,000000001"),
        ("1E-10", "1E-10"),
    ],
)
def test_format_number_should_use_exponent_only_from_1e15_or_below_1e_minus_9(zahl, text):
    assert format_number(Decimal(zahl)) == text


def test_format_plain_should_write_small_numbers_without_exponent():
    assert format_plain(Decimal("1E-10")) == "0,0000000001"


def test_format_plain_should_write_large_negative_numbers_with_typographic_minus():
    assert format_plain(Decimal("-2.5E16")) == "−25000000000000000"


def test_format_cents_should_round_to_two_decimals_with_comma():
    assert format_cents(Decimal("12.5")) == "12,50"


def test_format_euro_should_append_euro_sign_to_cents():
    assert format_euro(Decimal("1050.167")) == "1050,17 €"


@pytest.mark.parametrize("fehler", [ValidationError, CalculationError])
def test_calculator_errors_should_share_base_class(fehler):
    assert issubclass(fehler, CalculatorError)


@pytest.mark.parametrize(
    "kuerzel", ["AAPL", "SAP.DE", "BRK-B", "^GDAXI", "EURUSD=X", "Z" * CODE_MAX_LENGTH]
)
def test_encode_code_should_be_reversed_by_decode_code(kuerzel):
    assert decode_code(encode_code(kuerzel)) == kuerzel


def test_encode_code_should_read_characters_as_digits_to_base_41():
    assert encode_code("A") == 1
    assert encode_code("AB") == 1 * 41 + 2


@pytest.mark.parametrize("kuerzel", ["", "aapl", "A B", "Z" * (CODE_MAX_LENGTH + 1)])
def test_encode_code_throws_validation_error_when_code_invalid(kuerzel):
    with pytest.raises(ValidationError, match="kein gültiges Kürzel"):
        encode_code(kuerzel)


@pytest.mark.parametrize(
    "wert",
    [
        pytest.param(Decimal(0), id="null"),
        pytest.param(Decimal(-1), id="negativ"),
        pytest.param(Decimal("1.5"), id="Bruch"),
        pytest.param(Decimal("Infinity"), id="unendlich"),
        pytest.param(Decimal(41), id="Ziffer 0"),
        pytest.param(Decimal(sum(41**k for k in range(CODE_MAX_LENGTH + 1))), id="17 Zeichen"),
    ],
)
def test_decode_code_throws_validation_error_when_value_is_no_code(wert):
    with pytest.raises(ValidationError, match="kein gültiges Kürzel"):
        decode_code(wert)


class ParameterDefTest:
    def test_is_choice_should_be_true_for_choices_or_search(self):
        assert ParameterDef("Einheit", choices=("B", "KiB")).is_choice
        assert ParameterDef("Aktie", search=keine_suche).is_choice
        assert not ParameterDef("Zahl").is_choice

    def test_allows_negative_should_follow_minimum(self):
        assert ParameterDef("Zahl").allows_negative
        assert ParameterDef("Temperatur", minimum=-10).allows_negative
        assert not ParameterDef("Betrag", minimum=0).allows_negative
        assert not ParameterDef("Einheit", choices=("B",)).allows_negative

    def test_allows_decimal_should_be_false_for_integers_and_choices(self):
        assert ParameterDef("Zahl").allows_decimal
        assert not ParameterDef("Laufzeit", integer=True).allows_decimal
        assert not ParameterDef("Einheit", choices=("B",)).allows_decimal

    @pytest.mark.parametrize(
        ("definition", "text"),
        [
            (ParameterDef("Aktie", search=keine_suche), "ein Treffer der Suche"),
            (ParameterDef("Einheit", choices=("B",)), "eine der angebotenen Auswahlmöglichkeiten"),
            (ParameterDef("Satz", "%", minimum=0, maximum=100), "Zahl von 0 bis 100 %"),
            (
                ParameterDef("Faktor", minimum=0, maximum=1, minimum_exclusive=True),
                "Zahl größer als 0 und höchstens 1",
            ),
            (ParameterDef("Laufzeit", "Monate", minimum=1, integer=True), "ganze Zahl ab 1 Monate"),
            (ParameterDef("Betrag", minimum=0, minimum_exclusive=True), "Zahl größer als 0"),
            (ParameterDef("Note", maximum=6), "Zahl bis 6"),
            (ParameterDef("Zahl"), "Zahl"),
        ],
    )
    def test_range_text_should_describe_allowed_values(self, definition, text):
        assert definition.range_text() == text

    @pytest.mark.parametrize(
        ("definition", "wert"),
        [
            (ParameterDef("Satz", minimum=0, maximum=100), Decimal(0)),
            (ParameterDef("Satz", minimum=0, maximum=100), Decimal(100)),
            (ParameterDef("Laufzeit", integer=True), Decimal("12.0")),
            (ParameterDef("Einheit", choices=("B", "KiB")), Decimal(1)),
            (ParameterDef("Binärzahl", digits="01"), Decimal(-101)),
            (ParameterDef("Aktie", search=keine_suche), encode_code("AAPL")),
        ],
    )
    def test_check_should_accept_value_inside_range(self, definition, wert):
        assert definition.check(wert) is None

    @pytest.mark.parametrize(
        ("definition", "wert", "meldung"),
        [
            pytest.param(
                ParameterDef("Zahl"), "Infinity", "Zahl: Bitte eine gültige Zahl eingeben.",
                id="unendlich",
            ),
            pytest.param(
                ParameterDef("Zins", "%", minimum=0), "-5", "Zins: Erlaubt ist eine Zahl ab 0 %.",
                id="unter Minimum",
            ),
            pytest.param(
                ParameterDef("Grundwert", minimum=0, minimum_exclusive=True), "0",
                "Grundwert: Erlaubt ist eine Zahl größer als 0.", id="auf ausgeschlossenem Minimum",
            ),
            pytest.param(
                ParameterDef("Satz", minimum=0, maximum=100), "101",
                "Satz: Erlaubt ist eine Zahl von 0 bis 100.", id="über Maximum",
            ),
            pytest.param(
                ParameterDef("Laufzeit", integer=True), "12.5",
                "Laufzeit: Erlaubt ist eine ganze Zahl.", id="keine ganze Zahl",
            ),
            pytest.param(
                ParameterDef("Binärzahl", digits="01"), "102",
                "Binärzahl: Erlaubt sind nur die Ziffern 0, 1.", id="falsche Ziffer",
            ),
            pytest.param(
                ParameterDef("Einheit", choices=("B", "KiB")), "2",
                "Einheit: Bitte eine Auswahl treffen.", id="Auswahl außerhalb",
            ),
            pytest.param(
                ParameterDef("Einheit", choices=("B", "KiB")), "0.5",
                "Einheit: Bitte eine Auswahl treffen.", id="Auswahl kein Index",
            ),
            pytest.param(
                ParameterDef("Aktie", search=keine_suche), "1.5",
                "Aktie: Bitte einen Treffer der Suche wählen.", id="kein Suchtreffer",
            ),
        ],
    )
    def test_check_throws_validation_error_when_value_invalid(self, definition, wert, meldung):
        with pytest.raises(ValidationError, match=f"^{re.escape(meldung)}$"):
            definition.check(Decimal(wert))


class BranchFunctionTest:
    def test_parameter_should_return_parameter_at_index(self):
        assert summenfunktion().parameter(1, [Decimal(2)]).name == "b"

    def test_parameter_throws_index_error_when_index_beyond_parameters(self):
        with pytest.raises(IndexError):
            summenfunktion().parameter(2, [])

    def test_parameter_should_repeat_last_parameter_when_repeat_last(self):
        assert summenfunktion(repeat_last=True).parameter(5, []).name == "b"

    def test_parameter_should_let_adjust_change_parameter_by_previous_values(self):
        def adjust(index, werte, basis):
            return ParameterDef(f"{basis.name}{index}", minimum=werte[0])

        parameter = summenfunktion(adjust=adjust).parameter(1, [Decimal(7)])
        assert (parameter.name, parameter.minimum) == ("b1", 7)

    def test_is_complete_should_require_every_parameter(self):
        assert not summenfunktion().is_complete(1)
        assert summenfunktion().is_complete(2)

    def test_run_should_compute_result_from_all_inputs(self):
        assert summenfunktion().run([Decimal(2), Decimal(3)]).value == 5

    def test_run_throws_validation_error_when_inputs_missing(self):
        with pytest.raises(ValidationError, match="fehlen"):
            summenfunktion().run([Decimal(2)])

    def test_run_throws_validation_error_when_any_input_outside_range(self):
        with pytest.raises(ValidationError, match="^b:"):
            summenfunktion().run([Decimal(2), Decimal(-3)])

    def test_run_throws_validation_error_when_combined_check_fails(self):
        def verschieden(werte):
            if werte[0] == werte[1]:
                raise ValidationError("a und b müssen verschieden sein")

        with pytest.raises(ValidationError, match="verschieden"):
            summenfunktion(check=verschieden).run([Decimal(2), Decimal(2)])

    @pytest.mark.parametrize("funktion", ECHTE_FUNKTIONEN)
    def test_description_should_fit_one_line_and_help_text_should_end_with_period(self, funktion):
        assert 0 < len(funktion.description) <= 80
        assert funktion.help_text.endswith(".")

    @pytest.mark.parametrize("funktion", MIT_BEISPIEL)
    def test_example_should_match_result_of_run(self, funktion):
        eingaben, erwartet = funktion.example
        assert funktion.run([to_decimal(wert) for wert in eingaben]).value == to_decimal(erwartet)

    @pytest.mark.parametrize("funktion", MIT_BEISPIEL)
    def test_run_should_label_each_item_once_and_list_main_value(self, funktion):
        eingaben, _erwartet = funktion.example
        ergebnis = funktion.run([to_decimal(wert) for wert in eingaben])
        beschriftungen = [item.label for item in ergebnis.items]
        assert beschriftungen and len(beschriftungen) == len(set(beschriftungen))
        assert ergebnis.value in [item.value for item in ergebnis.items]


class ZweiModi(BranchModule):
    title = "Zwei Modi"
    modes = ("a", "b")

    def functions(self, mode=None):
        return (summenfunktion(), BranchFunction(f"nur_{mode}", "", "", "", (), summe))


class BranchModuleTest:
    def test_branch_name_should_be_title_without_history_name(self):
        assert ZweiModi().branch_name == "Zwei Modi"

    def test_branch_name_should_prefer_history_name(self):
        modul = ZweiModi()
        modul.history_name = "Rechner"
        assert modul.branch_name == "Rechner"

    def test_all_functions_should_collect_functions_of_every_mode(self):
        assert [f.key for f in ZweiModi().all_functions()] == ["summe", "nur_a", "summe", "nur_b"]

    def test_all_functions_should_return_functions_when_module_has_no_modes(self):
        modul = ZweiModi()
        modul.modes = ()
        assert [f.key for f in modul.all_functions()] == ["summe", "nur_None"]

    def test_function_should_find_function_by_key_in_given_mode(self):
        assert ZweiModi().function("nur_b", "b").key == "nur_b"

    def test_function_throws_key_error_when_key_unknown(self):
        with pytest.raises(KeyError):
            ZweiModi().function("nur_b", "a")

    def test_functions_throws_not_implemented_error_on_base_class(self):
        with pytest.raises(NotImplementedError):
            BranchModule.functions(ZweiModi())
