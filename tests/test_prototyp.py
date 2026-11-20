from datetime import date
from decimal import Decimal

from PyQt6 import QtWidgets

from prototyp.gui_prototyp import (
    DARK,
    LIGHT,
    MODULES,
    InputDialog,
    PrototypeWindow,
    build_stylesheet,
    day_label,
    format_euro,
    format_plain,
    instalment_plan,
    parse_number,
)

CREDIT = MODULES[1]
TERM_LOAN = CREDIT.functions[1]
MATH = MODULES[2]


def lookup(module_name, key):
    module = next(module for module in MODULES if module.name == module_name)
    return module, next(function for function in module.functions if function.key == key)


def entered(module, function, values):
    dialog = InputDialog(module, function)
    for value in values:
        dialog.field.setText(value)
        dialog.confirm()
    return dialog


def test_t30_instalment_plan():
    assert instalment_plan(12000, 10, 12) == (
        Decimal("1054.99"),
        Decimal("1055.00"),
        Decimal("659.89"),
    )


def test_format_euro_uses_german_separators():
    assert format_euro(Decimal("1054.99")) == "1.054,99 €"


def test_parse_number_reads_decimal_comma():
    assert parse_number("0,125") == 0.125
    assert parse_number("") is None


def test_format_plain_groups_thousands_and_keeps_cents():
    assert format_plain(1_000_000) == "1.000.000"
    assert format_plain(0.01) == "0,01"
    assert format_plain(999_999_999_999.99) == "999.999.999.999,99"


def test_day_label_names_today_yesterday_and_weekday():
    today = date(2026, 11, 20)
    assert day_label(today, today) == "Heute · 20.11.2026"
    assert day_label(date(2026, 11, 19), today) == "Gestern · 19.11.2026"
    assert day_label(date(2026, 11, 16), today) == "Montag · 16.11.2026"


def test_all_six_modules_are_shown(app):
    window = PrototypeWindow()
    names = [window.tabs.tabText(index) for index in range(window.tabs.count())]
    assert names == ["Prozent", "Kredit", "Mathe", "Schule", "IT", "Finanzen"]


def test_input_dialog_walks_through_all_parameters(app):
    dialog = InputDialog(CREDIT, TERM_LOAN)
    assert dialog.progress.text() == "PARAMETER 1 VON 3"
    for text in ("12000", "10", "12"):
        dialog.field.setText(text)
        dialog.keys["OK"].click()
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert dialog.texts == ["12000", "10", "12"]


def test_input_dialog_rejects_value_outside_range(app):
    dialog = InputDialog(CREDIT, TERM_LOAN)
    dialog.field.setText("12000")
    dialog.confirm()
    dialog.field.setText("50")
    dialog.confirm()
    assert dialog.index == 1
    assert "0,01 bis 30" in dialog.error.text()


def test_t31_interest_rate_has_no_sign_key(app):
    dialog = InputDialog(CREDIT, TERM_LOAN)
    dialog.field.setText("12000")
    dialog.confirm()
    assert not dialog.keys["±"].isEnabled()


def test_t42_factorial_locks_comma_and_sign(app):
    dialog = InputDialog(MATH, MATH.functions[0])
    assert not dialog.keys[","].isEnabled()
    assert not dialog.keys["±"].isEnabled()


def test_keypad_builds_number_with_sign_and_comma(app):
    dialog = InputDialog(MATH, MATH.functions[4])
    for key in ("0", ",", "1", ",", "2", "5", "±"):
        dialog.press(key)
    assert dialog.field.text() == "-0,125"
    dialog.press("⌫")
    assert dialog.field.text() == "-0,12"


def test_finished_loan_is_listed_with_t30_values(app):
    window = PrototypeWindow()
    before = window.history.entries
    dialog = entered(CREDIT, TERM_LOAN, ("12000", "10", "12"))
    window.record(CREDIT, TERM_LOAN, dialog.entries, dialog.numbers)
    assert window.history.entries == before + 1
    last = window.history.topLevelItem(window.history.topLevelItemCount() - 1).text(0)
    assert "12000 €, 10 % p. a., 12 Monate" in last
    assert "Rate 1.054,99 €" in last
    assert "Zinsen gesamt 659,89 €" in last


def test_t50_grades_are_collected_until_finished(app):
    module, function = lookup("Schule", "grades")
    dialog = entered(module, function, ("1", "2", "2"))
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted
    assert dialog.progress.text().startswith("NOTE 4")
    assert "bisher: 1; 2; 2" in dialog.hint.text()
    dialog.field.setText("3")
    dialog.finish()
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    window = PrototypeWindow()
    window.record(module, function, dialog.entries, dialog.numbers)
    last = window.history.topLevelItem(window.history.topLevelItemCount() - 1).text(0)
    assert "1; 2; 2; 3" in last


def test_finish_needs_at_least_one_grade(app):
    module, function = lookup("Schule", "points")
    dialog = InputDialog(module, function)
    assert not dialog.finish_button.isEnabled()
    dialog.finish()
    assert dialog.result() != QtWidgets.QDialog.DialogCode.Accepted


def test_finish_button_only_for_lists(app):
    assert InputDialog(CREDIT, TERM_LOAN).finish_button.isHidden()


def test_binary_system_unlocks_only_zero_and_one(app):
    module, function = lookup("IT", "number_systems")
    dialog = InputDialog(module, function)
    assert dialog.keypad.isHidden()
    dialog.choose("Binär (2)")
    assert not dialog.keypad.isHidden()
    assert dialog.param_name.text() == "Binärzahl"
    assert dialog.keys["1"].isEnabled()
    assert not dialog.keys["2"].isEnabled()
    assert not dialog.keys["9"].isEnabled()


def test_short_choice_lists_are_buttons_long_ones_a_dropdown(app):
    module, function = lookup("IT", "number_systems")
    buttons = InputDialog(module, function).choice_box.findChildren(QtWidgets.QPushButton)
    assert [button.text() for button in buttons] == [
        "Binär (2)", "Ternär (3)", "Oktal (8)", "Dezimal (10)"
    ]
    module, function = lookup("Finanzen", "stock")
    dialog = InputDialog(module, function)
    assert dialog.choice_list.count() == 15


def test_currency_amount_uses_source_currency_as_unit(app):
    module, function = lookup("Finanzen", "currency")
    dialog = InputDialog(module, function)
    dialog.choice_list.setCurrentText("USD")
    dialog.choose_from_list()
    dialog.choose("EUR")
    assert dialog.param_name.text() == "Betrag in USD"
    dialog.field.setText("100")
    dialog.confirm()
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    window = PrototypeWindow()
    window.record(module, function, dialog.entries, dialog.numbers)
    last = window.history.topLevelItem(window.history.topLevelItemCount() - 1).text(0)
    assert "USD, EUR, 100 USD" in last
    assert "Live-Abfrage" in last


def test_t80_cancelled_input_adds_nothing(app, monkeypatch):
    window = PrototypeWindow()
    before = window.history.entries
    monkeypatch.setattr(
        InputDialog, "exec", lambda self: QtWidgets.QDialog.DialogCode.Rejected
    )
    window.run_function(CREDIT, TERM_LOAN)
    assert window.history.entries == before


def test_clear_history_empties_list(app):
    window = PrototypeWindow()
    window.history.clear_entries()
    assert window.history.entries == 0
    assert window.history.topLevelItemCount() == 0


def test_theme_switch_keeps_menu_and_button_in_sync(app):
    window = PrototypeWindow()
    window.set_theme(LIGHT)
    assert window.property("theme") == LIGHT
    assert window.light_action.isChecked()
    assert window.calculator.theme_button.isChecked()
    window.calculator.theme_button.click()
    assert window.theme_name == DARK
    assert not window.light_action.isChecked()


def test_font_size_scales_stylesheet_but_not_keypad():
    sheet = build_stylesheet(20, "Arial", "#123456")
    assert "QWidget { color: #FFFFFF; font-size: 26px; }" in sheet
    assert 'QFrame#frm_calc_body QPushButton[role="digit"] { font-size: 26px; }' in sheet
    assert 'QWidget { font-family: "Arial"; }' in sheet
    assert "background: #123456;" in sheet


def test_calculator_keys_build_expression(app):
    calculator = PrototypeWindow().calculator
    for key in ("1", "+", "2"):
        calculator.press(key)
    assert calculator.expression == "1 + 2"
    calculator.press("⌫")
    assert calculator.expression == "1 +"


def test_calculator_placeholders_show_notice(app):
    calculator = PrototypeWindow().calculator
    notices: list[str] = []
    calculator.notice.connect(notices.append)
    calculator.press("=")
    assert notices
    assert calculator.expression == "2 + 4 × 2,6 − 2 × (0,5 − 2)"
