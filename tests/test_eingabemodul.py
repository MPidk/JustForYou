import os
from decimal import Decimal

import pytest
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtTest import QTest

from eingabemodul.input_dialog import InputDialog, ask_values, zahl_abfragen
from eingabemodul.input_panel import InputPanel
from eingabemodul.input_values import list_entries, parse_number
from eingabemodul.side_calculator import NR_PREFIX, SideCalculatorDialog
from eingabemodul.widgets import (
    SOFT_HYPHEN,
    ButtonGrid,
    make_button,
    make_key,
    needed_size,
    size_keypad,
    wrap_label,
)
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
CURRENCIES = ("EUR", "USD", "GBP", "CHF", "JPY", "CNY", "PLN", "SEK")
CURRENCY = BranchFunction(
    key="waehrung",
    title="Währung",
    description="",
    help_text="",
    parameters=(ParameterDef("Quellwährung", choices=CURRENCIES), ParameterDef("Betrag")),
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
GRADE_LIST = BranchFunction(
    key="notenliste",
    title="Notenauswertung",
    description="",
    help_text="Durchschnitt = Summe der Noten / Anzahl",
    parameters=(ParameterDef("Note", minimum=1, maximum=6, integer=True),),
    compute=_result,
    repeat_last=True,
    list_input=True,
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
def make_panel(qt_app):
    """Eingabefeld in einem eigenen Fenster; ``panel.finished_values``/``panel.cancel_count``."""
    created = []

    def make(function, callback=None):
        host = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(host)
        panel = InputPanel()
        layout.addWidget(panel)
        panel.finished_values = []
        panel.cancel_count = 0

        def cancelled():
            panel.cancel_count += 1

        panel.finished.connect(panel.finished_values.append)
        panel.cancelled.connect(cancelled)
        host.resize(420, 640)
        host.show()
        panel.start(function, callback)
        created.append(host)
        return panel

    yield make
    for host in created:
        host.hide()
        host.deleteLater()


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


def key(widget, name):
    button = widget.findChild(QtWidgets.QPushButton, name)
    assert button is not None, name
    return button


def press(widget, *names):
    for name in names:
        key(widget, name).click()


def enter(panel, text):
    panel.le_value.setText(text)
    panel.btn_ok.click()


def test_parse_number_is_exact_decimal():
    assert parse_number("0,1") == Decimal("0.1")
    assert parse_number("526,55") == Decimal("526.55")
    assert isinstance(parse_number("3"), Decimal)


def test_parse_number_reads_german_decimal_comma():
    assert parse_number("12,5") == 12.5
    assert parse_number("1.5") == 1.5
    assert parse_number("-3") == -3
    assert parse_number(",5") == 0.5
    assert parse_number("1,5E+20") == 1.5e20
    for text in ("", "1,2,3", "abc", "--1", "1-"):
        with pytest.raises(ValidationError):
            parse_number(text)


def test_list_entries_split_at_comma_semicolon_and_space():
    assert list_entries("1, 2;3  4") == [(0, "1"), (3, "2"), (5, "3"), (8, "4")]
    assert list_entries(" , ") == []


def test_shows_title_parameter_unit_range_and_progress(make_panel):
    panel = make_panel(LOAN)

    assert panel.is_active()
    assert panel.lbl_title.text() == "Ratenkredit"
    assert panel.lbl_title.toolTip() == LOAN.description
    assert panel.lbl_description.isHidden()
    assert panel.lbl_progress.text() == "Parameter 1 von 3"
    assert panel.lbl_parameter.text() == "Kreditbetrag (€)"
    assert "größer als 0" in panel.lbl_range.text()
    assert panel.lbl_unit.text() == "€"
    assert panel.lst_values.isHidden()


def test_idle_panel_ignores_input(qt_app):
    panel = InputPanel()
    assert not panel.is_active()
    assert panel.current_parameter() is None
    assert not panel.wdg_input.isEnabled()
    assert panel.offer_value(5) is False
    assert panel.confirm() is False
    assert panel.finish() is False
    panel.deleteLater()


def test_locks_sign_and_comma_from_parameter(make_panel):
    panel = make_panel(LOAN)
    assert not key(panel, "btn_key_sign").isEnabled()
    assert key(panel, "btn_key_comma").isEnabled()

    enter(panel, "12000")
    enter(panel, "10")
    assert panel.lbl_progress.text() == "Parameter 3 von 3"
    assert not key(panel, "btn_key_comma").isEnabled()

    assert key(make_panel(TEMPERATURE), "btn_key_sign").isEnabled()


def test_locks_digits_outside_parameter_digits(make_panel):
    panel = make_panel(BINARY)

    assert key(panel, "btn_key_0").isEnabled()
    assert key(panel, "btn_key_1").isEnabled()
    for digit in "23456789":
        assert not key(panel, f"btn_key_{digit}").isEnabled()
    press(panel, "btn_key_1", "btn_key_2", "btn_key_0")
    assert panel.le_value.text() == "10"


def test_physical_keyboard_respects_locks(make_panel):
    binary = make_panel(BINARY)
    QTest.keyClicks(binary.le_value, "1021,5-")
    assert binary.le_value.text() == "101"
    assert "nicht möglich" in binary.lbl_error.text()

    signed = make_panel(TEMPERATURE)
    QTest.keyClicks(signed.le_value, "-12.5")
    assert signed.le_value.text() == "-12,5"

    loan = make_panel(LOAN)
    QTest.keyClicks(loan.le_value, ".5x")
    assert loan.le_value.text() == "0,5"


def test_screen_keys_edit_the_field(make_panel):
    panel = make_panel(TEMPERATURE)

    press(panel, "btn_key_1", "btn_key_2", "btn_key_comma", "btn_key_5", "btn_key_sign")
    assert panel.le_value.text() == "-12,5"
    press(panel, "btn_key_sign", "btn_key_backspace")
    assert panel.le_value.text() == "12,"
    press(panel, "btn_key_clear")
    assert panel.le_value.text() == ""


def test_invalid_value_shows_range_and_asks_again(make_panel):
    panel = make_panel(LOAN)
    enter(panel, "12000")

    enter(panel, "150")
    assert panel.lbl_progress.text() == "Parameter 2 von 3"
    assert "0 bis 100" in panel.lbl_error.text()
    assert panel.lbl_error.isVisible()
    assert panel.le_value.property("state") == "error"
    assert panel.values() == [12000]

    enter(panel, "10")
    assert panel.lbl_progress.text() == "Parameter 3 von 3"
    assert panel.lbl_error.isHidden()
    assert panel.le_value.property("state") == ""


def test_empty_input_reports_error_with_range(make_panel):
    panel = make_panel(LOAN)
    panel.btn_ok.click()

    assert "Bitte einen Wert eingeben" in panel.lbl_error.text()
    assert "größer als 0" in panel.lbl_error.text()


def test_function_check_rejects_combination(make_panel):
    panel = make_panel(INTERVAL)
    enter(panel, "5")
    enter(panel, "3")

    assert "größer als der Anfang" in panel.lbl_error.text()
    assert panel.values() == [5]
    enter(panel, "7")
    assert panel.finished_values == [[5, 7]]
    assert not panel.is_active()


def test_enter_confirms_and_lists_previous_values(make_panel):
    panel = make_panel(LOAN)
    QTest.keyClicks(panel.le_value, "12000")
    QTest.keyClick(panel.le_value, QtCore.Qt.Key.Key_Return)

    assert panel.lst_values.item(0).text() == "Kreditbetrag: 12000 €"
    QTest.keyClicks(panel.le_value, "10,5")
    QTest.keyClick(panel.le_value, QtCore.Qt.Key.Key_Enter)
    assert panel.lst_values.item(1).text() == "Zinssatz: 10,5 %"
    QTest.keyClicks(panel.le_value, "12")
    QTest.keyClick(panel.le_value, QtCore.Qt.Key.Key_Return)

    assert panel.finished_values == [[12000, 10.5, 12]]


def test_escape_and_cancel_button_cancel(make_panel):
    panel = make_panel(LOAN)
    QTest.keyClick(panel.le_value, QtCore.Qt.Key.Key_Escape)
    assert panel.cancel_count == 1
    assert not panel.is_active()
    assert not panel.wdg_input.isEnabled()

    other = make_panel(LOAN)
    enter(other, "12000")
    other.btn_cancel.click()
    assert other.cancel_count == 1
    assert other.finished_values == []


def test_start_again_discards_running_input(make_panel):
    panel = make_panel(LOAN)
    enter(panel, "12000")
    panel.start(TEMPERATURE)

    assert panel.values() == []
    assert panel.lbl_title.text() == "Temperatur"
    assert panel.cancel_count == 0


def test_few_choices_show_buttons_instead_of_keypad(make_panel):
    panel = make_panel(DATA)
    enter(panel, "1")

    assert panel.lbl_progress.text() == "Parameter 2 von 2"
    assert panel.frm_keypad.isHidden()
    assert panel.le_value.isHidden()
    assert not panel.grd_choices.isHidden()
    assert panel.frm_select.isHidden()
    assert panel.btn_side.isHidden()
    assert key(panel, "btn_choice_1").text() == "KiB"

    key(panel, "btn_choice_2").click()
    assert panel.finished_values == [[1, 2]]
    assert panel.lst_values.item(1).text() == "Einheit: MiB"


def test_many_choices_show_a_dropdown(make_panel):
    panel = make_panel(CURRENCY)

    assert not panel.frm_select.isHidden()
    assert panel.grd_choices.isHidden()
    assert panel.grd_choices.buttons() == []
    assert panel.frm_keypad.isHidden()
    items = [panel.cmb_choice.itemText(index) for index in range(panel.cmb_choice.count())]
    assert items == list(CURRENCIES)

    panel.cmb_choice.setCurrentIndex(CURRENCIES.index("CHF"))
    panel.btn_choice_ok.click()
    assert panel.values() == [3]
    assert panel.lst_values.item(0).text() == "Quellwährung: CHF"
    assert panel.frm_select.isHidden()
    assert not panel.le_value.isHidden()


def test_enter_takes_the_dropdown_choice(make_panel):
    panel = make_panel(CURRENCY)
    panel.cmb_choice.setCurrentIndex(1)
    QTest.keyClick(panel.cmb_choice, QtCore.Qt.Key.Key_Return)
    assert panel.values() == [1]


SYSTEMS = BranchFunction(
    key="zahlensysteme",
    title="Zahlensysteme",
    description="",
    help_text="",
    parameters=(
        ParameterDef("Quellsystem", choices=("Binär (2)", "Oktal (8)", "Dezimal (10)")),
        ParameterDef("Zahl", minimum=0, integer=True),
    ),
    compute=_result,
)


def settle():
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def test_choice_buttons_are_visible_when_the_first_parameter_is_a_choice(make_panel):
    panel = make_panel(SYSTEMS)
    settle()
    buttons = panel.grd_choices.buttons()
    assert [button.text() for button in buttons] == list(SYSTEMS.parameters[0].choices)
    assert all(button.isVisible() for button in buttons)
    assert panel.grd_choices.height() > 0
    assert all(button.height() > 0 for button in buttons)

    panel.start(DATA)
    enter(panel, "1")
    panel.start(SYSTEMS)
    settle()
    assert all(button.isVisible() for button in panel.grd_choices.buttons())


def test_previous_inputs_stand_above_the_current_parameter(make_panel):
    panel = make_panel(LOAN)
    enter(panel, "12000")
    layout = panel.lay_content
    assert layout.indexOf(panel.frm_values) < layout.indexOf(panel.lbl_parameter)
    assert layout.indexOf(panel.frm_values) < layout.indexOf(panel.frm_keypad)
    assert "zum Ändern anklicken" in panel.lbl_values_title.text()


def test_back_button_reopens_the_last_input_with_its_value(make_panel):
    panel = make_panel(LOAN)
    assert not panel.btn_back.isEnabled()
    enter(panel, "12000")
    enter(panel, "10,5")
    panel.le_value.setText("12")
    assert panel.btn_back.isEnabled()

    panel.btn_back.click()
    assert panel.values() == [12000]
    assert panel.lbl_parameter.text() == "Zinssatz (%)"
    assert panel.le_value.text() == "10,5"
    assert panel.le_value.selectedText() == "10,5"
    assert panel.lst_values.count() == 1

    panel.type_text("8")
    panel.btn_ok.click()
    assert panel.values() == [12000, 8]
    assert panel.le_value.text() == "12"
    panel.btn_ok.click()
    assert panel.finished_values == [[12000, 8, 12]]


def test_click_on_a_previous_input_jumps_back_to_it(make_panel):
    panel = make_panel(LOAN)
    enter(panel, "12000")
    enter(panel, "10,5")
    settle()
    item = panel.lst_values.item(0)
    rect = panel.lst_values.visualItemRect(item)
    QTest.mouseClick(
        panel.lst_values.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=rect.center()
    )
    assert panel.values() == []
    assert panel.lbl_parameter.text() == "Kreditbetrag (€)"
    assert panel.le_value.text() == "12000"
    panel.btn_ok.click()
    assert panel.le_value.text() == "10,5"
    panel.btn_ok.click()
    assert panel.values() == [12000, 10.5]
    assert panel.le_value.text() == ""


def test_going_back_to_a_choice_names_the_former_choice(make_panel):
    panel = make_panel(SYSTEMS)
    key(panel, "btn_choice_1").click()
    panel.le_value.setText("17")
    assert panel.go_back(0)
    assert panel.values() == []
    assert "Bisher: Oktal (8)" in panel.lbl_range.text()
    key(panel, "btn_choice_2").click()
    assert panel.le_value.text() == "17"
    assert not panel.go_back(5)


def test_going_back_in_a_list_offers_all_later_values(make_panel):
    panel = make_panel(GRADE_LIST)
    enter(panel, "1, 2, 2, 3")
    assert panel.go_back(1)
    assert panel.values() == [1]
    assert panel.le_value.text() == "2, 2, 3"
    panel.btn_done.click()
    assert panel.finished_values == [[1, 2, 2, 3]]


def test_panel_keys_stay_round_in_any_size(make_panel):
    panel = make_panel(LOAN)
    panel.setStyleSheet(panel.styleSheet() + '\nQPushButton[key="true"] { border-radius: 48px; }')
    for height in (420, 640, 900):
        panel.window().resize(420, height)
        settle()
        for button in (*panel.digit_keys.values(), panel.btn_ok, panel.btn_key_comma):
            half = min(button.width(), button.height()) // 2
            assert button.styleSheet() == f"border-radius: {half}px;", (height, button.text())


def test_repeat_last_counts_values_and_finishes(make_panel):
    panel = make_panel(GRADES)

    assert "Note 1" in panel.lbl_progress.text()
    assert not panel.btn_done.isHidden()
    assert not panel.btn_done.isEnabled()
    panel.le_value.setText("2")
    assert panel.btn_done.isEnabled()
    panel.btn_ok.click()
    assert "Note 2" in panel.lbl_progress.text()
    assert panel.btn_done.isEnabled()

    enter(panel, "7")
    assert "1 bis 6" in panel.lbl_error.text()
    panel.le_value.setText("3")
    panel.btn_done.click()

    assert panel.finished_values == [[2, 3]]
    assert panel.lst_values.item(1).text() == "Note 2: 3"


def test_comma_is_a_decimal_comma_without_list_input(make_panel):
    panel = make_panel(GRADES)
    QTest.keyClicks(panel.le_value, "1,")
    assert panel.le_value.text() == "1"
    assert "Komma" in panel.lbl_error.text()


def test_list_input_takes_all_values_at_once(make_panel):
    panel = make_panel(GRADE_LIST)
    assert "mehrere Werte mit Komma trennen" in panel.lbl_range.text()
    assert panel.le_value.placeholderText() == "z. B. 1, 2, 2, 3"

    QTest.keyClicks(panel.le_value, "1,2;2 3")
    assert panel.le_value.text() == "1, 2, 2, 3"
    assert panel.btn_done.isEnabled()
    panel.btn_ok.click()
    assert panel.values() == [1, 2, 2, 3]
    assert panel.lst_values.count() == 4
    assert "Note 5" in panel.lbl_progress.text()

    enter(panel, "4")
    panel.btn_done.click()
    assert panel.finished_values == [[1, 2, 2, 3, 4]]


def test_list_input_names_the_invalid_entry(make_panel):
    panel = make_panel(GRADE_LIST)
    enter(panel, "1, 7, 2")

    assert "Eintrag 2 „7“" in panel.lbl_error.text()
    assert "1 bis 6" in panel.lbl_error.text()
    assert panel.values() == []
    assert panel.le_value.selectedText() == "7"


def test_list_comma_key_separates_values(make_panel):
    panel = make_panel(GRADE_LIST)
    press(panel, "btn_key_1", "btn_key_comma", "btn_key_comma", "btn_key_2")
    assert panel.le_value.text() == "1, 2"
    assert key(panel, "btn_key_comma").toolTip() == "Trenner zwischen mehreren Werten"
    panel.btn_done.click()
    assert panel.finished_values == [[1, 2]]


def test_done_hidden_for_fixed_parameter_count(make_panel):
    assert make_panel(LOAN).btn_done.isHidden()


def test_help_shows_help_text_and_current_range(make_panel, monkeypatch):
    shown = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "information", lambda *args: shown.append(args)
    )
    panel = make_panel(LOAN)
    enter(panel, "12000")
    panel.btn_help.click()

    parent, title, text = shown[0]
    assert parent is panel
    assert "Ratenkredit" in title
    assert LOAN.help_text in text
    assert "Zinssatz (%)" in text
    assert "Zahl von 0 bis 100 %" in text


def test_help_for_list_input_explains_the_list(make_panel):
    assert "„1, 2, 2, 3“" in make_panel(GRADE_LIST).help_text()


def test_offer_value_puts_number_into_field_without_confirming(make_panel):
    panel = make_panel(LOAN)
    assert panel.offer_value(12000.5) is True
    assert panel.le_value.text() == "12000,5"
    assert panel.values() == []
    panel.btn_ok.click()
    assert panel.values() == [12000.5]


def test_offer_value_rejects_value_outside_the_parameter(make_panel):
    panel = make_panel(LOAN)
    enter(panel, "12000")
    enter(panel, "10")
    panel.le_value.setText("1")
    assert panel.offer_value(12.5) is False
    assert panel.le_value.text() == "1"
    assert "12,5 lässt sich nicht übernehmen" in panel.lbl_error.text()
    assert "ganze Zahl" in panel.lbl_error.text()


def test_offer_value_appends_to_a_list(make_panel):
    panel = make_panel(GRADE_LIST)
    panel.le_value.setText("1, 2")
    assert panel.offer_value(3) is True
    assert panel.le_value.text() == "1, 2, 3"


def test_offer_value_during_a_choice_shows_hint(make_panel):
    panel = make_panel(DATA)
    enter(panel, "1")
    assert panel.accepts_numbers() is False
    assert panel.offer_value(2) is False
    assert "ist eine Auswahl" in panel.lbl_error.text()


def test_handle_key_types_into_the_field_from_outside(make_panel):
    panel = make_panel(LOAN)
    for char in "12":
        event = QtGui.QKeyEvent(
            QtCore.QEvent.Type.KeyPress, ord(char), QtCore.Qt.KeyboardModifier.NoModifier, char
        )
        assert panel.handle_key(event) is True
    assert panel.le_value.text() == "12"
    copy = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_C, QtCore.Qt.KeyboardModifier.ControlModifier
    )
    assert panel.handle_key(copy) is False
    escape = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Escape, QtCore.Qt.KeyboardModifier.NoModifier
    )
    assert panel.handle_key(escape) is True
    assert panel.cancel_count == 1
    assert panel.handle_key(escape) is False


def test_panel_takes_its_keys_before_window_shortcuts(make_panel):
    panel = make_panel(LOAN)
    window = panel.window()
    fired = []
    shortcut = QtGui.QShortcut(QtGui.QKeySequence("5"), window)
    shortcut.activated.connect(lambda: fired.append(True))
    panel.le_value.setFocus()
    QTest.keyClick(panel.le_value, QtCore.Qt.Key.Key_5)
    assert panel.le_value.text() == "5"
    assert fired == []


def test_dialog_wraps_the_panel(qt_app):
    dialog = InputDialog(LOAN)
    try:
        assert dialog.windowTitle() == "Ratenkredit"
        assert dialog.panel.lbl_title.isHidden()
        assert not dialog.panel.lbl_description.isHidden()
        assert dialog.current_parameter().name == "Kreditbetrag"
    finally:
        dialog.deleteLater()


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
        dialog.panel.btn_cancel.click()
        return dialog.result()

    monkeypatch.setattr(InputDialog, "exec", run)
    assert ask_values(LOAN, on_side_calculation=lambda *args: calls.append(args)) is None
    assert calls == []


def test_zahl_abfragen_asks_exactly_one_parameter(qt_app, monkeypatch):
    seen = []

    def run(dialog):
        seen.append(dialog.panel.lbl_progress.text())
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


def test_side_calculation_fills_input_field(make_panel, monkeypatch):
    calls = []

    def run(side):
        side.type_text("15×1=")
        side.btn_take.click()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    panel = make_panel(LOAN, lambda task, result: calls.append((task, result)))
    enter(panel, "12000")
    panel.btn_side.click()

    assert panel.le_value.text() == "15"
    assert calls == [("NR: 15×1", "15")]
    panel.btn_ok.click()
    assert panel.values() == [12000, 15]


def test_side_calculation_cannot_take_an_invalid_value(make_panel, monkeypatch):
    seen = {}

    def run(side):
        side.type_text("150×1=")
        seen["enabled"] = side.btn_take.isEnabled()
        seen["tip"] = side.btn_take.toolTip()
        seen["error"] = side.lbl_error.text()
        side.btn_take.click()
        seen["open"] = side.result() != ACCEPTED
        side.type_text("÷3=")
        seen["enabled_after"] = side.btn_take.isEnabled()
        side.btn_take.click()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    panel = make_panel(LOAN)
    enter(panel, "12000")
    panel.btn_side.click()

    assert seen["enabled"] is False
    assert "150 lässt sich nicht übernehmen" in seen["tip"]
    assert "0 bis 100" in seen["tip"]
    assert seen["error"] == seen["tip"]
    assert seen["open"]
    assert seen["enabled_after"] is True
    assert panel.le_value.text() == "50"


@pytest.mark.parametrize(
    ("parameter", "result", "reason"),
    [
        (ParameterDef("n", minimum=0, maximum=170, integer=True), 2.5, "ganze Zahl"),
        (ParameterDef("Binärzahl", minimum=0, integer=True, digits="01"), 12, "Ziffern 0, 1"),
    ],
)
def test_side_calculator_names_the_reason_on_hover(make_side, parameter, result, reason):
    function = BranchFunction("f", "F", "", "", (parameter,), _result)
    panel = InputPanel()
    panel.start(function)
    dialog = SideCalculatorDialog(validate=panel.value_problem)
    try:
        dialog.type_text(f"{result}=".replace(".", ","))
        assert not dialog.btn_take.isEnabled()
        assert reason in dialog.btn_take.toolTip()
        dialog.btn_key_clear.click()
        assert dialog.btn_take.toolTip() == "Ergebnis in das Eingabefeld übernehmen"
    finally:
        dialog.deleteLater()
        panel.deleteLater()


def test_discarded_side_calculation_leaves_field(make_panel, monkeypatch):
    calls = []

    def run(side):
        side.type_text("2+2=")
        side.btn_discard.click()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    panel = make_panel(LOAN, lambda task, result: calls.append((task, result)))
    panel.le_value.setText("5")
    panel.btn_side.click()

    assert panel.le_value.text() == "5"
    assert calls == [("NR: 2+2", "4")]


def test_side_calculator_continues_with_very_small_result(make_side):
    calls = []
    dialog = make_side(lambda task, result: calls.append((task, result)))
    dialog.type_text("1/10000000000=")
    dialog.type_text("*2=")
    assert dialog.result_value == Decimal("2E-10")
    assert len(calls) == 2


def chars_fit(width):
    return lambda text: len(text) <= width


def test_wrap_label_breaks_at_spaces_hyphens_and_soft_hyphens():
    assert wrap_label("Hilfe anzeigen", chars_fit(20)) == "Hilfe anzeigen"
    assert wrap_label("Hilfe anzeigen", chars_fit(8)) == "Hilfe\nanzeigen"
    assert wrap_label(f"Neben{SOFT_HYPHEN}rechnung", chars_fit(8)) == "Neben-\nrechnung"
    assert wrap_label("Ein-Aus", chars_fit(4)) == "Ein-\nAus"
    assert wrap_label("Nebenrechnung", chars_fit(6)) is None
    assert wrap_label("Nebenrechnung", chars_fit(6), split_words=True) == "Neben-\nrechn-\nung"


@pytest.mark.parametrize("points", [10, 24, 32])
def test_button_grid_never_cuts_texts(qt_app, points):
    host = QtWidgets.QWidget()
    host.setStyleSheet(f"QWidget {{ font-size: {points}pt; }}")
    layout = QtWidgets.QVBoxLayout(host)
    grid = ButtonGrid("grd_test", 4)
    labels = (f"Neben{SOFT_HYPHEN}rechnung", "Hilfe", "Fertig", f"Ab{SOFT_HYPHEN}brechen")
    buttons = [make_button(f"btn_{index}", label.replace(SOFT_HYPHEN, "")) for index, label in
               enumerate(labels)]
    for button, label in zip(buttons, labels, strict=True):
        grid.add_button(button, label)
    layout.addWidget(grid)
    try:
        for width in (300, 420, 900):
            host.resize(width, 600)
            host.show()
            for _ in range(3):
                QtWidgets.QApplication.processEvents()
            for button in buttons:
                needed = needed_size(button, button.text())
                assert button.width() >= needed.width(), (width, button.text())
                assert button.height() >= needed.height(), (width, button.text())
                assert button.geometry().right() < grid.width()
    finally:
        host.deleteLater()


def test_keys_grow_with_their_font(qt_app):
    host = QtWidgets.QWidget()
    host.setStyleSheet("QWidget { font-size: 32pt; }")
    key_button = make_key("btn_key_backspace", "⌫", "func")
    key_button.setParent(host)
    host.show()
    try:
        key_button.ensurePolished()
        hint = key_button.minimumSizeHint()
        text = key_button.fontMetrics().horizontalAdvance("⌫")
        assert hint.width() >= text
        assert hint.height() >= key_button.fontMetrics().height()
    finally:
        host.deleteLater()


def test_side_calculator_takes_the_calculator_key_size(make_side):
    dialog = make_side()
    dialog.set_key_size(80, 15)
    keys = [b for b in dialog.frm_keypad.findChildren(QtWidgets.QPushButton) if b.property("key")]
    assert keys
    assert {(key.maximumWidth(), key.maximumHeight()) for key in keys} == {(80, 80)}


def test_size_keypad_widens_keys_over_several_columns(qt_app):
    holder = QtWidgets.QWidget()
    grid = QtWidgets.QGridLayout(holder)
    single = make_key("btn_a", "1", "digit")
    wide = make_key("btn_b", "0", "digit")
    grid.addWidget(single, 0, 0)
    grid.addWidget(wide, 1, 0, 1, 2)
    size_keypad(grid, 60, 10, minimum=40)
    assert (single.maximumWidth(), single.maximumHeight()) == (60, 60)
    assert (wide.maximumWidth(), wide.maximumHeight()) == (130, 60)
    assert (wide.minimumWidth(), wide.minimumHeight()) == (90, 40)
    assert grid.horizontalSpacing() == grid.verticalSpacing() == 10
    holder.deleteLater()


CONVERSION = BranchFunction(
    key="umrechnung",
    title="Umrechnung",
    description="",
    help_text="",
    parameters=(ParameterDef("Betrag"), ParameterDef("Zielwährung", choices=CURRENCIES)),
    compute=_result,
)


@pytest.mark.parametrize("function", [DATA, CONVERSION], ids=["auswahlknoepfe", "auswahlliste"])
def test_previous_inputs_stay_compact_when_a_choice_follows(make_panel, function):
    """Ohne Tastatur darf der freie Platz nicht in „Bisherige Eingaben“ landen."""
    panel = make_panel(function)
    enter(panel, "1")
    settle()
    assert panel.frm_keypad.isHidden()
    frame = panel.frm_values
    assert frame.height() == frame.heightForWidth(frame.width())
