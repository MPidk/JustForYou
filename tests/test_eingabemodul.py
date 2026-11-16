import os

import pytest
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtTest import QTest

from eingabemodul.input_dialog import InputDialog, ask_values, parse_number, zahl_abfragen
from eingabemodul.side_calculator import NR_PREFIX, SideCalculatorDialog
from grundrechner.mod_calcbase import (
    BranchFunction,
    FunctionResult,
    ParameterDef,
    ValidationError,
)

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected


def _result(values):
    return FunctionResult(task="Test", result="ok", value=sum(values))


def _ascending(values):
    if len(values) == 2 and values[1] <= values[0]:
        raise ValidationError("Das Ende muss größer als der Anfang sein.")


LOAN = BranchFunction(
    key="ratenkredit",
    title="Ratenkredit",
    description="Monatliche Rate eines Kredits berechnen.",
    help_text="Rate = Kreditbetrag · q / (1 − (1 + q)^−n) mit q = Zinssatz / 12.",
    parameters=(
        ParameterDef("Kreditbetrag", "€", minimum=0, minimum_exclusive=True),
        ParameterDef("Zinssatz", "%", minimum=0, maximum=100),
        ParameterDef("Laufzeit", "Monate", minimum=1, maximum=600, integer=True),
    ),
    compute=_result,
)
TEMPERATURE = BranchFunction(
    key="temperatur",
    title="Temperatur",
    description="",
    help_text="",
    parameters=(ParameterDef("Temperatur", "°C", minimum=-273.15),),
    compute=_result,
)
BINARY = BranchFunction(
    key="binaer",
    title="Zahlensysteme",
    description="",
    help_text="",
    parameters=(ParameterDef("Binärzahl", minimum=0, integer=True, digits="01"),),
    compute=_result,
)
DATA = BranchFunction(
    key="datenmengen",
    title="Datenmengen",
    description="",
    help_text="Byte = Menge · 1024^Stufe",
    parameters=(
        ParameterDef("Menge", minimum=0),
        ParameterDef("Einheit", choices=("Byte", "KiB", "MiB")),
    ),
    compute=_result,
)
GRADES = BranchFunction(
    key="notenauswertung",
    title="Notenauswertung",
    description="",
    help_text="Durchschnitt = Summe der Noten / Anzahl",
    parameters=(ParameterDef("Note", minimum=1, maximum=6, integer=True),),
    compute=_result,
    repeat_last=True,
)
INTERVAL = BranchFunction(
    key="intervall",
    title="Intervall",
    description="",
    help_text="",
    parameters=(ParameterDef("Anfang"), ParameterDef("Ende")),
    compute=_result,
    check=_ascending,
)


@pytest.fixture(scope="module")
def qt_app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def make_dialog(qt_app):
    created = []

    def make(function, callback=None):
        dialog = InputDialog(function, on_side_calculation=callback)
        dialog.show()
        created.append(dialog)
        return dialog

    yield make
    for dialog in created:
        dialog.hide()
        dialog.deleteLater()


@pytest.fixture
def make_side(qt_app):
    created = []

    def make(callback=None):
        dialog = SideCalculatorDialog(on_calculation=callback)
        dialog.show()
        created.append(dialog)
        return dialog

    yield make
    for dialog in created:
        dialog.hide()
        dialog.deleteLater()


def key(dialog, name):
    button = dialog.findChild(QtWidgets.QPushButton, name)
    assert button is not None, name
    return button


def press(dialog, *names):
    for name in names:
        key(dialog, name).click()


def enter(dialog, text):
    dialog.le_value.setText(text)
    dialog.btn_ok.click()


def test_parse_number_reads_german_decimal_comma():
    assert parse_number("12,5") == 12.5
    assert parse_number("1.5") == 1.5
    assert parse_number("-3") == -3
    assert parse_number(",5") == 0.5
    assert parse_number("1,5E+20") == 1.5e20
    for text in ("", "1,2,3", "abc", "--1", "1-"):
        with pytest.raises(ValidationError):
            parse_number(text)


def test_shows_parameter_unit_range_and_progress(make_dialog):
    dialog = make_dialog(LOAN)

    assert dialog.windowTitle() == "Ratenkredit"
    assert dialog.lbl_progress.text() == "Parameter 1 von 3"
    assert dialog.lbl_parameter.text() == "Kreditbetrag (€)"
    assert "größer als 0" in dialog.lbl_range.text()
    assert dialog.lbl_unit.text() == "€"
    assert dialog.lst_values.isHidden()


def test_locks_sign_and_comma_from_parameter(make_dialog):
    dialog = make_dialog(LOAN)
    assert not key(dialog, "btn_key_sign").isEnabled()
    assert key(dialog, "btn_key_comma").isEnabled()

    enter(dialog, "12000")
    enter(dialog, "10")
    assert dialog.lbl_progress.text() == "Parameter 3 von 3"
    assert not key(dialog, "btn_key_comma").isEnabled()

    assert key(make_dialog(TEMPERATURE), "btn_key_sign").isEnabled()


def test_locks_digits_outside_parameter_digits(make_dialog):
    dialog = make_dialog(BINARY)

    assert key(dialog, "btn_key_0").isEnabled()
    assert key(dialog, "btn_key_1").isEnabled()
    for digit in "23456789":
        assert not key(dialog, f"btn_key_{digit}").isEnabled()
    press(dialog, "btn_key_1", "btn_key_2", "btn_key_0")
    assert dialog.le_value.text() == "10"


def test_physical_keyboard_respects_locks(make_dialog):
    binary = make_dialog(BINARY)
    QTest.keyClicks(binary.le_value, "1021,5-")
    assert binary.le_value.text() == "101"
    assert "nicht möglich" in binary.lbl_error.text()

    signed = make_dialog(TEMPERATURE)
    QTest.keyClicks(signed.le_value, "-12.5")
    assert signed.le_value.text() == "-12,5"

    loan = make_dialog(LOAN)
    QTest.keyClicks(loan.le_value, ".5x")
    assert loan.le_value.text() == "0,5"


def test_screen_keys_edit_the_field(make_dialog):
    dialog = make_dialog(TEMPERATURE)

    press(dialog, "btn_key_1", "btn_key_2", "btn_key_comma", "btn_key_5", "btn_key_sign")
    assert dialog.le_value.text() == "-12,5"
    press(dialog, "btn_key_sign", "btn_key_backspace")
    assert dialog.le_value.text() == "12,"
    press(dialog, "btn_key_clear")
    assert dialog.le_value.text() == ""


def test_invalid_value_shows_range_and_asks_again(make_dialog):
    dialog = make_dialog(LOAN)
    enter(dialog, "12000")

    enter(dialog, "150")
    assert dialog.lbl_progress.text() == "Parameter 2 von 3"
    assert "0 bis 100" in dialog.lbl_error.text()
    assert dialog.lbl_error.isVisible()
    assert dialog.le_value.property("state") == "error"
    assert dialog.values() == [12000]

    enter(dialog, "10")
    assert dialog.lbl_progress.text() == "Parameter 3 von 3"
    assert dialog.lbl_error.isHidden()
    assert dialog.le_value.property("state") == ""


def test_empty_input_reports_error_with_range(make_dialog):
    dialog = make_dialog(LOAN)
    dialog.btn_ok.click()

    assert "Bitte einen Wert eingeben" in dialog.lbl_error.text()
    assert "größer als 0" in dialog.lbl_error.text()


def test_function_check_rejects_combination(make_dialog):
    dialog = make_dialog(INTERVAL)
    enter(dialog, "5")
    enter(dialog, "3")

    assert "größer als der Anfang" in dialog.lbl_error.text()
    assert dialog.values() == [5]
    enter(dialog, "7")
    assert dialog.result() == ACCEPTED
    assert dialog.values() == [5, 7]


def test_enter_confirms_and_lists_previous_values(make_dialog):
    dialog = make_dialog(LOAN)
    QTest.keyClicks(dialog.le_value, "12000")
    QTest.keyClick(dialog.le_value, QtCore.Qt.Key.Key_Return)

    assert dialog.lst_values.item(0).text() == "Kreditbetrag: 12000 €"
    QTest.keyClicks(dialog.le_value, "10,5")
    QTest.keyClick(dialog.le_value, QtCore.Qt.Key.Key_Enter)
    assert dialog.lst_values.item(1).text() == "Zinssatz: 10,5 %"
    QTest.keyClicks(dialog.le_value, "12")
    QTest.keyClick(dialog.le_value, QtCore.Qt.Key.Key_Return)

    assert dialog.result() == ACCEPTED
    assert dialog.values() == [12000, 10.5, 12]


def test_escape_cancels(make_dialog):
    dialog = make_dialog(LOAN)
    QTest.keyClick(dialog.le_value, QtCore.Qt.Key.Key_Escape)

    assert dialog.result() == REJECTED
    assert not dialog.isVisible()


def test_choices_show_buttons_instead_of_keypad(make_dialog):
    dialog = make_dialog(DATA)
    enter(dialog, "1")

    assert dialog.lbl_progress.text() == "Parameter 2 von 2"
    assert dialog.frm_keypad.isHidden()
    assert dialog.le_value.isHidden()
    assert not dialog.frm_choices.isHidden()
    assert not dialog.btn_side.isEnabled()
    assert dialog.btn_side.isHidden()
    assert key(dialog, "btn_choice_1").text() == "KiB"

    key(dialog, "btn_choice_2").click()
    assert dialog.result() == ACCEPTED
    assert dialog.values() == [1, 2]
    assert dialog.lst_values.item(1).text() == "Einheit: MiB"


def test_repeat_last_counts_values_and_finishes(make_dialog):
    dialog = make_dialog(GRADES)

    assert "Note 1" in dialog.lbl_progress.text()
    assert not dialog.btn_done.isHidden()
    assert not dialog.btn_done.isEnabled()
    dialog.le_value.setText("2")
    assert dialog.btn_done.isEnabled()
    dialog.btn_ok.click()
    assert "Note 2" in dialog.lbl_progress.text()
    assert dialog.btn_done.isEnabled()

    enter(dialog, "7")
    assert "1 bis 6" in dialog.lbl_error.text()
    dialog.le_value.setText("3")
    dialog.btn_done.click()

    assert dialog.result() == ACCEPTED
    assert dialog.values() == [2, 3]
    assert dialog.lst_values.item(1).text() == "Note 2: 3"


def test_done_hidden_for_fixed_parameter_count(make_dialog):
    assert make_dialog(LOAN).btn_done.isHidden()


def test_help_shows_help_text_and_current_range(make_dialog, monkeypatch):
    shown = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "information", lambda *args: shown.append(args)
    )
    dialog = make_dialog(LOAN)
    enter(dialog, "12000")
    dialog.btn_help.click()

    parent, title, text = shown[0]
    assert parent is dialog
    assert "Ratenkredit" in title
    assert LOAN.help_text in text
    assert "Zinssatz (%)" in text
    assert "Zahl von 0 bis 100 %" in text


def test_ask_values_returns_values(qt_app, monkeypatch):
    def run(dialog):
        for text in ("12000", "10", "12"):
            dialog.type_text(text)
            dialog.confirm()
        return dialog.result()

    monkeypatch.setattr(InputDialog, "exec", run)
    assert ask_values(LOAN) == [12000, 10, 12]


def test_ask_values_returns_none_on_cancel(qt_app, monkeypatch):
    calls = []

    def run(dialog):
        dialog.type_text("12000")
        dialog.confirm()
        dialog.btn_cancel.click()
        return dialog.result()

    monkeypatch.setattr(InputDialog, "exec", run)
    assert ask_values(LOAN, on_side_calculation=lambda *args: calls.append(args)) is None
    assert calls == []


def test_zahl_abfragen_asks_exactly_one_parameter(qt_app, monkeypatch):
    seen = []

    def run(dialog):
        seen.append(dialog.lbl_progress.text())
        dialog.type_text("42")
        dialog.confirm()
        return dialog.result()

    monkeypatch.setattr(InputDialog, "exec", run)
    assert zahl_abfragen(ParameterDef("Basis", minimum=0)) == 42
    assert seen == ["Parameter 1 von 1"]

    monkeypatch.setattr(InputDialog, "exec", lambda dialog: REJECTED)
    assert zahl_abfragen(ParameterDef("Basis")) is None


def test_side_calculator_reports_each_valid_calculation(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    assert not dialog.btn_take.isEnabled()

    press(dialog, "btn_key_1", "btn_key_2", "btn_key_times", "btn_key_3", "btn_key_equals")
    assert calls == [(NR_PREFIX + "12×3", "36")]
    assert dialog.lbl_result.text() == "= 36"
    assert dialog.btn_take.isEnabled()

    press(dialog, "btn_key_equals")
    assert len(calls) == 1
    dialog.btn_take.click()
    assert dialog.result() == ACCEPTED
    assert dialog.result_value == 36


def test_side_calculator_error_has_no_callback(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    press(dialog, "btn_key_5", "btn_key_divide", "btn_key_0", "btn_key_equals")

    assert calls == []
    assert "Division" in dialog.lbl_error.text()
    assert not dialog.btn_take.isEnabled()
    dialog.btn_take.click()
    assert dialog.isVisible()

    press(dialog, "btn_key_clear", "btn_key_open", "btn_key_1", "btn_key_plus", "btn_key_equals")
    assert calls == []
    assert dialog.lbl_error.text()


def test_side_calculator_keyboard_and_continue_with_result(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    QTest.keyClicks(dialog.le_expression, "2.5*4")
    assert dialog.le_expression.text() == "2,5×4"
    QTest.keyClick(dialog.le_expression, QtCore.Qt.Key.Key_Return)
    assert calls == [("NR: 2,5×4", "10")]

    QTest.keyClicks(dialog.le_expression, "-1")
    assert dialog.le_expression.text() == "10−1"
    assert not dialog.btn_take.isEnabled()
    QTest.keyClicks(dialog.le_expression, "=")
    assert calls[-1] == ("NR: 10−1", "9")

    QTest.keyClicks(dialog.le_expression, "7")
    assert dialog.le_expression.text() == "7"
    QTest.keyClicks(dialog.le_expression, "a")
    assert dialog.le_expression.text() == "7"
    assert "nicht möglich" in dialog.lbl_error.text()


def test_side_calculator_discard_keeps_history_entry(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    dialog.type_text("2+2=")
    dialog.btn_discard.click()

    assert dialog.result() == REJECTED
    assert dialog.result_value is None
    assert calls == [("NR: 2+2", "4")]


def test_side_calculation_fills_input_field(make_dialog, monkeypatch):
    calls = []

    def run(side):
        side.type_text("150×1=")
        side.btn_take.click()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    dialog = make_dialog(LOAN, lambda task, result: calls.append((task, result)))
    enter(dialog, "12000")
    dialog.btn_side.click()

    assert dialog.le_value.text() == "150"
    assert calls == [("NR: 150×1", "150")]
    dialog.btn_ok.click()
    assert "0 bis 100" in dialog.lbl_error.text()
    assert dialog.values() == [12000]


def test_discarded_side_calculation_leaves_field(make_dialog, monkeypatch):
    calls = []

    def run(side):
        side.type_text("2+2=")
        side.btn_discard.click()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    dialog = make_dialog(LOAN, lambda task, result: calls.append((task, result)))
    dialog.le_value.setText("5")
    dialog.btn_side.click()

    assert dialog.le_value.text() == "5"
    assert calls == [("NR: 2+2", "4")]


def test_side_calculator_continues_with_very_small_result(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    dialog.type_text("1/10000000000=")
    dialog.type_text("*2=")
    assert dialog.result_value == 2e-10
    assert len(calls) == 2
