import threading
import time
from datetime import UTC, date, datetime, timedelta

import pytest
from config import PALETTE_DARK
from PyQt6 import QtCore
from PyQt6.QtCore import QPoint, QThreadPool
from PyQt6.QtGui import QKeyEvent, QPalette, QTextDocument
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QInputDialog, QLabel, QMessageBox

from branchenmodule import mod_finance
from branchenmodule.mod_finance import FinanceCalculator
from grundrechner.mod_calcbase import CalculationResult
from mainwindow.mainwindow import (
    BRANCH_ROLE,
    COUNT_ROLE,
    NUMPAD_KEYS,
    RESULT_ROLE,
    TAB_TILES,
    TIME_ROLE,
    WEEKDAYS,
    StockChart,
    make_palette,
)

KEYS = {
    "0": "np_0",
    "1": "np_1",
    "2": "np_2",
    "3": "np_3",
    "4": "np_4",
    "5": "np_5",
    "6": "np_6",
    "7": "np_7",
    "8": "np_8",
    "9": "np_9",
    ",": "np_comma",
    "+": "np_plus",
    "-": "np_minus",
    "*": "np_multi",
    "/": "np_divide",
    "(": "np_bracket_open",
    ")": "np_bracket_close",
    "=": "np_exec",
}


OBJECT_CHAR = "\ufffc"


def shown_text(window):
    return window.te_eingabe.toPlainText()


def press(window, keys):
    for key in keys:
        getattr(window, KEYS[key]).click()


def history(window):
    cursor = window.connection.cursor()
    cursor.execute("SELECT calculation, result, branch_id FROM CALCULATIONS ORDER BY id;")
    return cursor.fetchall()


@pytest.fixture
def warnings(monkeypatch):
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: messages.append(text))
    return messages


def test_basic_calculation_is_saved(window):
    press(window, "2+3=")
    assert history(window) == [("2+3", "5", 1)]
    assert "= 5" in window.input_text
    assert "1" in window.status_calc_count.text()


def test_repeated_equals_saves_once(window):
    press(window, "2+3==")
    assert len(history(window)) == 1


def test_t12_error_is_not_saved(window, warnings):
    press(window, "5/0=")
    assert history(window) == []
    assert "Division" in warnings[0]


def test_operator_after_result_continues(window):
    press(window, "2+3=*2=")
    assert history(window)[-1] == ("5×2", "10", 1)


def test_percent_buttons(window):
    press(window, "200")
    window.btn_prc_dazu.click()
    press(window, "19=")
    assert history(window) == [("200 %dazu 19", "238", 4)]


def test_percent_rate_has_unit(window):
    press(window, "80")
    window.btn_prc_satz.click()
    press(window, "20=")
    assert history(window)[0][1] == "25 %"


def test_gross_shows_cents_and_tax(window):
    press(window, "100")
    window.btn_br_net.click()
    press(window, "19=")
    assert history(window)[0][1] == "119,00 € (MwSt 19,00 €)"


def test_percent_buttons_remaining(window):
    for button, expected in ((window.btn_prc_weg, "170"), (window.btn_prc_davon, "24")):
        window.on_np_clear_clicked()
        press(window, "200")
        button.click()
        press(window, "15=" if button is window.btn_prc_weg else "12=")
        assert history(window)[-1][1] == expected
    window.on_np_clear_clicked()
    press(window, "119")
    window.btn_net_br.click()
    press(window, "19=")
    assert history(window)[-1][1] == "100,00 € (MwSt 19,00 €)"


def test_grades_valid(window):
    window.te_grades.setPlainText("10, 11, 12")
    window.btn_grades.click()
    assert window.sb_grades_count.value() == 3
    assert window.dsb_grades_avg.value() == 11
    assert window.le_grades_recommendation.text() == "11 Punkte (Note 2)"
    assert history(window)[0][2] == 3


def test_grades_invalid_does_not_crash_or_save(window, warnings):
    window.te_grades.setPlainText("16")
    window.btn_grades.click()
    assert history(window) == []
    assert "von 0 bis 15" in warnings[0]


@pytest.mark.parametrize(
    "name",
    [
        "dsb_kreditbetrag_2",
        "dsb_ratenhoehe_2",
        "dsb_zielrate_2",
        "dsb_zinsen_2",
        "dsb_src_amount",
        "dsb_target_amount",
        "doubleSpinBox_4",
        "doubleSpinBox_5",
    ],
)
def test_amount_fields_are_not_capped_at_two_digits(window, name):
    field = getattr(window, name)
    field.setValue(1234567.89)
    assert field.value() == 1234567.89


def test_term_and_interest_fields_allow_three_digits(window):
    window.sb_laufzeit_2.setValue(360)
    window.dsb_zinssatz_2.setValue(120)
    window.spinBox_2.setValue(24)
    assert window.sb_laufzeit_2.value() == 360
    assert window.dsb_zinssatz_2.value() == 120
    assert window.spinBox_2.value() == 24


def fill_credit(window, credit, percent, months, payment):
    window.dsb_kreditbetrag_2.setValue(credit)
    window.dsb_zinssatz_2.setValue(percent)
    window.sb_laufzeit_2.setValue(months)
    window.dsb_ratenhoehe_2.setValue(payment)


def test_t30_credit_tab_computes_rate(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    assert window.dsb_ratenhoehe_2.value() == 1054.99
    assert window.dsb_zinsen_2.value() == 659.88
    assert history(window) == [
        (
            "Ratenkredit: 12000 €, Zinsen 10 %, Laufzeit 12 Monate",
            "Rate 1054,99 €, Zinsen gesamt 659,88 €",
            5,
        )
    ]


def test_credit_recomputes_same_field(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    window.sb_laufzeit_2.setValue(24)
    window.btn_credits.click()
    assert window.dsb_ratenhoehe_2.value() < 1054.99


def test_credit_term_shows_final_installment(window):
    fill_credit(window, 1000, 5, 0, 300)
    window.btn_credits.click()
    assert window.sb_laufzeit_2.value() == 4
    assert window.dsb_zielrate_2.value() == 0
    assert "Schlussrate" in history(window)[0][1]


def state(window, name):
    return getattr(window, f"label_state_{name}").text()


def test_credit_tab_shows_what_is_needed_at_start(window):
    assert "3 der 4 Felder" in window.label_credit_hint.text()
    assert "auf 0 bleibt" in window.label_credit_hint.text()
    assert window.btn_credits.isEnabled() is False
    assert window.tile_titles[window.btn_credits].text() == "Kreditberechnung"


def test_credit_fields_do_not_predict_the_result(window):
    for name in ("kreditbetrag", "zinssatz", "laufzeit", "ratenhoehe"):
        assert state(window, name) == ""
    fill_credit(window, 12000, 10, 12, 0)
    assert state(window, "ratenhoehe") == ""


def test_credit_button_unlocks_when_complete(window):
    fill_credit(window, 12000, 10, 12, 0)
    assert window.btn_credits.isEnabled() is True
    assert window.tile_titles[window.btn_credits].text() == "Ratenhöhe berechnen"


def test_credit_target_follows_the_free_field(window):
    fill_credit(window, 12000, 10, 0, 500)
    assert window.tile_titles[window.btn_credits].text() == "Laufzeit berechnen"


def test_credit_fields_are_tinted_while_several_are_open(window):
    plain = QApplication.palette().color(QPalette.ColorRole.Base)
    assert window.dsb_kreditbetrag_2.palette().color(QPalette.ColorRole.Base) != plain
    fill_credit(window, 12000, 10, 12, 0)
    assert window.dsb_kreditbetrag_2.palette().color(QPalette.ColorRole.Base) == plain
    assert window.dsb_ratenhoehe_2.palette().color(QPalette.ColorRole.Base) == plain


def test_final_rate_field_only_counts_when_checked(window):
    assert window.dsb_zielrate_2.isEnabled() is False
    assert state(window, "zielrate") == "optional"
    window.cb_zielrate_2.setChecked(True)
    assert window.dsb_zielrate_2.isEnabled() is True
    assert state(window, "zielrate") == ""
    assert "4 der 5 Felder" in window.label_credit_hint.text()


def test_credit_keeps_given_final_rate_when_term_is_computed(window):
    window.cb_zielrate_2.setChecked(True)
    window.dsb_zielrate_2.setValue(100)
    fill_credit(window, 1000, 5, 0, 300)
    window.btn_credits.click()
    assert window.dsb_zielrate_2.value() == 100


def test_interest_field_is_result_only(window):
    assert window.dsb_zinsen_2.isReadOnly() is True
    assert state(window, "zinsen") == "Ergebnis"


def test_credit_state_after_calculation(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    assert state(window, "ratenhoehe") == "berechnet"
    assert window.tile_titles[window.btn_credits].text() == "Ratenhöhe neu berechnen"
    assert window.btn_credits.isEnabled() is True


def test_editing_computed_value_ends_recalculation(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    window.dsb_ratenhoehe_2.setValue(999)
    assert window.btn_credits.isEnabled() is False
    assert window.tile_titles[window.btn_credits].text() == "Kreditberechnung"
    assert "auf 0" in window.label_credit_hint.text()


def test_field_is_editable_before_calculation(window):
    fill_credit(window, 12000, 10, 12, 0)
    assert window.dsb_ratenhoehe_2.isReadOnly() is False


def test_computed_field_is_read_only(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    assert window.dsb_ratenhoehe_2.isReadOnly() is True
    assert window.dsb_kreditbetrag_2.isReadOnly() is False


def test_computed_field_stays_locked_after_recalculation(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    window.sb_laufzeit_2.setValue(24)
    window.btn_credits.click()
    assert window.dsb_ratenhoehe_2.isReadOnly() is True


def test_computed_field_unlocks_when_other_field_is_freed(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    window.sb_laufzeit_2.setValue(0)
    assert window.dsb_ratenhoehe_2.isReadOnly() is False
    assert window.tile_titles[window.btn_credits].text() == "Laufzeit berechnen"


def test_inherit_does_not_write_into_locked_field(window):
    fill_credit(window, 12000, 10, 12, 0)
    window.btn_credits.click()
    press(window, "6*7=")
    window.np_inherit.click()
    window._inherit_into(window.dsb_ratenhoehe_2)
    assert window.dsb_ratenhoehe_2.value() == 1054.99
    assert "keinen Wert" in window.status_bar.currentMessage()
    window._end_inherit("")


def calculate_credit(window, credit, percent, months, payment):
    fill_credit(window, credit, percent, months, payment)
    window.btn_credits.click()


def credit_fields(window):
    return (
        window.dsb_kreditbetrag_2.value(),
        window.dsb_zinssatz_2.value(),
        window.sb_laufzeit_2.value(),
        window.dsb_ratenhoehe_2.value(),
    )


def clear_credit(window):
    fill_credit(window, 0, 0, 0, 0)


def test_history_click_restores_rate_calculation(window):
    calculate_credit(window, 12000, 10, 12, 0)
    clear_credit(window)
    window._history_clicked(entry_index(window, 0, 0))
    assert credit_fields(window) == (12000, 10, 12, 0)
    assert window.tabWidget.currentWidget() is window.tab_5
    assert window.tile_titles[window.btn_credits].text() == "Ratenhöhe berechnen"
    assert window.dsb_ratenhoehe_2.isReadOnly() is False
    assert window.dsb_zinsen_2.value() == 0
    window.btn_credits.click()
    assert window.dsb_ratenhoehe_2.value() == 1054.99


def test_history_click_keeps_decimals(window):
    calculate_credit(window, 12000.5, 7.25, 24, 0)
    clear_credit(window)
    window._history_clicked(entry_index(window, 0, 0))
    assert credit_fields(window) == (12000.5, 7.25, 24, 0)


def test_history_click_restores_term_calculation(window):
    calculate_credit(window, 1000, 5, 0, 300)
    clear_credit(window)
    window._history_clicked(entry_index(window, 0, 0))
    assert credit_fields(window) == (1000, 5, 0, 300)
    assert window.tile_titles[window.btn_credits].text() == "Laufzeit berechnen"
    assert window.dsb_zielrate_2.value() == 0


def test_history_click_restores_principal_calculation(window):
    calculate_credit(window, 0, 10, 12, 1054.99)
    assert history(window)[0][0] == "Ratenkredit: Zinsen 10 %, Laufzeit 12 Monate, Rate 1054,99 €"
    assert history(window)[0][1].startswith("Kreditbetrag")
    window._history_clicked(entry_index(window, 0, 0))
    assert credit_fields(window) == (0, 10, 12, 1054.99)
    assert window.tile_titles[window.btn_credits].text() == "Kreditbetrag berechnen"


def test_history_click_restores_interest_rate_calculation(window):
    calculate_credit(window, 12000, 0, 12, 1054.99)
    window._history_clicked(entry_index(window, 0, 0))
    assert credit_fields(window) == (12000, 0, 12, 1054.99)
    assert window.tile_titles[window.btn_credits].text() == "Zinssatz berechnen"


def test_history_click_restores_given_final_rate(window):
    window.cb_zielrate_2.setChecked(True)
    window.dsb_zielrate_2.setValue(2000)
    calculate_credit(window, 12000, 10, 12, 0)
    window.cb_zielrate_2.setChecked(False)
    clear_credit(window)
    window._history_clicked(entry_index(window, 0, 0))
    assert window.cb_zielrate_2.isChecked() is True
    assert window.dsb_zielrate_2.value() == 2000


def test_history_click_restores_computed_final_rate(window):
    window.cb_zielrate_2.setChecked(True)
    calculate_credit(window, 12000, 10, 12, 500)
    assert history(window)[0][1].startswith("Zielrate")
    window.cb_zielrate_2.setChecked(False)
    window._history_clicked(entry_index(window, 0, 0))
    assert window.cb_zielrate_2.isChecked() is True
    assert window.tile_titles[window.btn_credits].text() == "Zielrate berechnen"


def test_history_click_unlocks_computed_field(window):
    calculate_credit(window, 12000, 10, 12, 0)
    assert window.dsb_ratenhoehe_2.isReadOnly() is True
    window._history_clicked(entry_index(window, 0, 0))
    assert window.dsb_ratenhoehe_2.isReadOnly() is False


def test_history_click_prefills_single_repayment(window, monkeypatch):
    answers = iter([(12000.5, True), (10.0, True)])
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *_a, **_k: next(answers))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (12, True))
    window._ask_single_repayment()

    shown = []

    def capture(_parent, _title, label, value, *_rest):
        shown.append((label, value))
        return value, False

    monkeypatch.setattr(QInputDialog, "getDouble", capture)
    window._history_clicked(entry_index(window, 0, 0))
    assert shown == [("Kreditbetrag [€]", 12000.5)]


def test_final_rate_stays_zero_without_checkbox(window):
    fill_credit(window, 1000, 5, 0, 300)
    window.btn_credits.click()
    assert window.dsb_zielrate_2.value() == 0
    assert "Schlussrate" in history(window)[0][1]


def test_unchecking_resets_final_rate(window):
    window.cb_zielrate_2.setChecked(True)
    window.dsb_zielrate_2.setValue(500)
    window.cb_zielrate_2.setChecked(False)
    assert window.dsb_zielrate_2.value() == 0


def test_credit_needs_exactly_one_empty_field(window):
    fill_credit(window, 12000, 0, 0, 0)
    assert window.btn_credits.isEnabled() is False
    window.btn_credits.click()
    assert history(window) == []


def test_currency_conversion(window, monkeypatch):
    monkeypatch.setattr(
        FinanceCalculator,
        "calculate",
        lambda _self, _src, amount, _target: CalculationResult(
            value=round(amount * 1.5, 6), expression="x"
        ),
    )
    window.dsb_src_amount.setValue(100)
    window.btn_currency_conversion.click()
    finish_background()
    assert window.dsb_target_amount.value() == 150
    assert history(window) == [("Währungsumrechnung: 100 EUR", "150,00 USD", 2)]


def test_conversion_network_error(window, monkeypatch, warnings):
    def fail(*_args, **_kwargs):
        raise OSError

    monkeypatch.setattr(mod_finance, "urlopen", fail)
    window.dsb_src_amount.setValue(1)
    window.btn_currency_conversion.click()
    finish_background()
    window.btn_stocks.click()
    finish_background()
    assert history(window) == []
    assert len(warnings) == 2


def test_swap_currencies(window):
    window.btn_conversion_change.click()
    assert window.cb_src_currency.currentText() == "USD"
    assert window.cb_target_currency.currentText() == "EUR"


def test_stock_quote(window, monkeypatch):
    monkeypatch.setattr(
        FinanceCalculator, "get_stock_history", lambda _self, _symbol: CHART_HISTORY
    )
    monkeypatch.setattr(
        FinanceCalculator,
        "get_stock_quote",
        lambda _self, symbol: CalculationResult(
            value=210.75, expression=f"Aktienkurs {symbol}", unit="€", detail="+1,00 %"
        ),
    )
    window.btn_stocks.click()
    finish_background()
    assert history(window) == [("Aktienkurs SAP.DE", "210,75 € (+1,00 %)", 2)]


def fill_it(window, depth, width, height):
    window.spinBox_2.setValue(depth)
    window.spinBox_3.setValue(width)
    window.spinBox_4.setValue(height)


def test_it_starts_in_image_mode_with_sensible_values(window):
    assert window.btn_it_image.isChecked() is True
    assert window.spinBox_5.isHidden() is True
    assert window.spinBox_6.isHidden() is True
    assert (window.spinBox_2.value(), window.spinBox_3.value(), window.spinBox_4.value()) == (
        24,
        1920,
        1080,
    )
    assert window.tile_titles[window.btn_credit_2].text() == "Bildgröße berechnen"


def test_it_video_mode_shows_rate_and_time(window):
    window.btn_it_video.click()
    assert window.btn_it_video.isChecked() is True
    assert window.btn_it_image.isChecked() is False
    assert window.spinBox_5.isHidden() is False
    assert window.label_10.isHidden() is False
    assert window.tile_titles[window.btn_credit_2].text() == "Videogröße berechnen"


def test_it_image_ignores_rate_and_time(window):
    fill_it(window, 24, 1920, 1080)
    window.spinBox_5.setValue(60)
    window.spinBox_6.setValue(100)
    window.btn_credit_2.click()
    assert window.doubleSpinBox_5.value() == 6.22
    assert window.doubleSpinBox_5.suffix() == " MB"
    assert window.doubleSpinBox_4.value() == 5.93
    assert window.doubleSpinBox_4.suffix() == " MiB"
    assert history(window) == [("Bild: 24 Bit, 1920 × 1080 Pixel", "6,2208 MB; 5,93262 MiB", 6)]


def test_it_video_uses_rate_and_time(window):
    window.btn_it_video.click()
    fill_it(window, 24, 1920, 1080)
    window.spinBox_5.setValue(25)
    window.spinBox_6.setValue(10)
    window.btn_credit_2.click()
    assert window.doubleSpinBox_5.value() == 1.56
    assert window.doubleSpinBox_5.suffix() == " GB"
    assert window.doubleSpinBox_4.suffix() == " GiB"
    assert history(window)[0][0] == "Video: 24 Bit, 1920 × 1080 Pixel, 25 FPS, 10 s"
    assert history(window)[0][2] == 6


def test_it_small_image_uses_small_unit(window):
    fill_it(window, 1, 8, 1)
    window.btn_credit_2.click()
    assert window.doubleSpinBox_5.value() == 1
    assert window.doubleSpinBox_5.suffix() == " B"


def test_it_result_fields_are_read_only(window):
    assert window.doubleSpinBox_4.isReadOnly() is True
    assert window.doubleSpinBox_5.isReadOnly() is True


def test_it_result_is_cleared_on_changes(window):
    window.btn_credit_2.click()
    assert window.doubleSpinBox_5.value() > 0
    window.spinBox_3.setValue(800)
    assert window.doubleSpinBox_5.value() == 0
    window.btn_credit_2.click()
    window.btn_it_video.click()
    assert window.doubleSpinBox_5.value() == 0
    assert window.doubleSpinBox_5.suffix() == " MB"


def test_it_too_large_result_warns(window, warnings):
    window.btn_it_video.click()
    window.spinBox_2.setValue(128)
    for field in (window.spinBox_3, window.spinBox_4, window.spinBox_5, window.spinBox_6):
        field.setValue(999999999)
    window.btn_credit_2.click()
    assert "zu groß" in warnings[0]
    assert history(window) == []


def start_inherit(window, keys="6*7="):
    press(window, keys)
    window.np_inherit.click()


def test_inherit_moves_result_into_clicked_field_and_marks_side_calculation(window):
    start_inherit(window)
    assert window.inherit_active is True
    assert QApplication.overrideCursor() is not None
    window._inherit_into(window.dsb_kreditbetrag_2)
    assert window.dsb_kreditbetrag_2.value() == 42
    assert window.inherit_active is False
    assert QApplication.overrideCursor() is None
    assert history(window)[0][0] == "NR: 6×7"


def test_real_click_on_finance_field_takes_result(window):
    window.tabWidget.setCurrentWidget(window.tab_2)
    QApplication.processEvents()
    start_inherit(window)
    QTest.mouseClick(window.dsb_src_amount.lineEdit(), QtCore.Qt.MouseButton.LeftButton)
    assert window.dsb_src_amount.value() == 42
    assert window.inherit_active is False


def test_real_click_on_credit_field_takes_result(window):
    window.tabWidget.setCurrentWidget(window.tab_5)
    QApplication.processEvents()
    start_inherit(window)
    QTest.mouseClick(window.dsb_kreditbetrag_2.lineEdit(), QtCore.Qt.MouseButton.LeftButton)
    assert window.dsb_kreditbetrag_2.value() == 42


def test_click_outside_a_field_keeps_inherit_running(window):
    start_inherit(window)
    QTest.mouseClick(window.te_eingabe.viewport(), QtCore.Qt.MouseButton.LeftButton)
    assert window.inherit_active is True
    window.np_inherit.click()
    assert window.inherit_active is False


def test_escape_cancels_inherit_without_clearing_input(window):
    start_inherit(window)
    text = window.input_text
    QTest.keyClick(window, QtCore.Qt.Key.Key_Escape)
    assert window.inherit_active is False
    assert window.input_text == text


def test_other_keys_pass_during_inherit(window):
    start_inherit(window)
    event = QKeyEvent(
        QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_A, QtCore.Qt.KeyboardModifier.NoModifier, "a"
    )
    assert window._handle_inherit_event(window, event) is False
    window._end_inherit("")


def test_inherit_target_resolves_inner_widgets(window):
    assert window._inherit_target(window.sb_laufzeit_2.lineEdit()) is window.sb_laufzeit_2
    assert window._inherit_target(window.te_grades.viewport()) is window.te_grades
    assert window._inherit_target(window.te_eingabe) is None


def test_inherit_without_result_warns(window, warnings):
    window.np_inherit.click()
    assert warnings
    assert window.inherit_active is False


def test_inherit_rejects_unsuitable_fields_and_keeps_running(window):
    start_inherit(window, "5/2=")
    window._inherit_into(window.sb_laufzeit_2)
    assert "ganze Zahlen" in window.status_bar.currentMessage()
    assert window.inherit_active is True
    window._inherit_into(window.dsb_zinsen_2)
    assert "keinen Wert" in window.status_bar.currentMessage()
    window._end_inherit("")


def test_inherit_rejects_out_of_range(window):
    start_inherit(window, "9999=")
    window._inherit_into(window.sb_laufzeit_2)
    assert "Erlaubt" in window.status_bar.currentMessage()
    window._end_inherit("")


def test_inherit_appends_to_grades(window):
    window.te_grades.setPlainText("10")
    start_inherit(window, "12=")
    window._inherit_into(window.te_grades)
    assert window.te_grades.toPlainText() == "10, 12"


def test_inherit_fills_empty_grades_and_rejects_invalid(window):
    start_inherit(window, "12=")
    window._inherit_into(window.te_grades)
    assert window.te_grades.toPlainText() == "12"
    window.on_np_clear_clicked()
    start_inherit(window, "16=")
    window._inherit_into(window.te_grades)
    assert "Notenpunkte" in window.status_bar.currentMessage()
    window._end_inherit("")


def test_closing_ends_inherit(window):
    start_inherit(window)
    window.close()
    assert QApplication.overrideCursor() is None


def test_numpad_dec_frac_key_replaces_square(window):
    assert not hasattr(window, "np_square")
    press(window, "1/8=")
    window.np_dec_frac.click()
    assert OBJECT_CHAR in shown_text(window)
    assert history(window)[-1] == ("0,125", "1/8", 1)


def test_only_source_amount_is_editable(window):
    assert window.dsb_src_amount.isReadOnly() is False
    assert window.dsb_target_amount.isReadOnly() is True


def test_target_amount_is_cleared_on_changes(window):
    window.dsb_target_amount.setValue(5)
    window.dsb_src_amount.setValue(1)
    assert window.dsb_target_amount.value() == 0
    window.dsb_target_amount.setValue(5)
    window.cb_target_currency.setCurrentIndex(2)
    assert window.dsb_target_amount.value() == 0
    window.dsb_target_amount.setValue(5)
    window.btn_conversion_change.click()
    assert window.dsb_target_amount.value() == 0


def test_operator_keys_show_math_signs(window):
    assert (window.np_minus.text(), window.np_multi.text(), window.np_divide.text()) == (
        "−",
        "×",
        "÷",
    )
    press(window, "8-2*3/4")
    assert window.input_text == "8−2×3÷4"
    press(window, "=")
    assert history(window)[0][1] == "6,5"


def test_sign_key_toggles_number(window):
    press(window, "5")
    window.np_minus_bracket.click()
    assert window.input_text == "−5"
    window.np_minus_bracket.click()
    assert window.input_text == "5"


def test_sign_key_after_minus_operator(window):
    press(window, "2-5")
    window.np_minus_bracket.click()
    assert window.input_text == "2−−5"
    press(window, "=")
    assert history(window)[0][1] == "7"


def test_sign_key_before_number(window):
    window.np_minus_bracket.click()
    press(window, "5+1=")
    assert history(window)[0][1] == "-4"


def test_sign_key_after_result(window):
    press(window, "2+3=")
    window.np_minus_bracket.click()
    assert window.input_text == "−Ans"
    press(window, "=")
    assert history(window)[-1][1] == "-5"


def test_sign_key_ignores_closing_bracket(window):
    press(window, "(2)")
    window.np_minus_bracket.click()
    assert window.input_text == "(2)"


def test_old_sign_notation_still_calculates(window):
    window._set_input("(-)5+1")
    press(window, "=")
    assert history(window)[0][1] == "-4"


def test_numpad_keys_have_symbol_and_caption(window):
    for name, symbol, caption in NUMPAD_KEYS:
        button = getattr(window, name)
        assert button.text() == ""
        assert [label.text() for label in button.findChildren(QLabel)] == [symbol, caption]


def test_decimal_fraction_needs_result(window, warnings):
    window.np_dec_frac.click()
    assert warnings


def test_decimal_fraction_is_stacked_and_saved(window):
    press(window, "1/8=")
    window.np_dec_frac.click()
    assert window.input_text == "0,125 = 1/8"
    assert "1/8" not in shown_text(window)
    assert OBJECT_CHAR in shown_text(window)
    assert history(window)[-1] == ("0,125", "1/8", 1)


def test_decimal_fraction_toggles_back(window):
    press(window, "1/8=")
    window.np_dec_frac.click()
    window.np_dec_frac.click()
    assert window.input_text == "= 0,125"
    assert len(history(window)) == 2


def test_mixed_number_is_saved(window):
    press(window, "3/2=")
    window.np_dec_frac.click()
    assert history(window)[-1][1] == "1 1/2"


def add_entry(window, moment, calculation="1+1", result="2"):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id, created_on) "
        "VALUES (?, ?, 1, ?);",
        (calculation, result, moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")),
    )
    window.connection.commit()
    window.refresh_list()


def day_index(window, row):
    return window.history_model.index(row, 0)


def entry_index(window, day_row, row):
    return window.history_model.index(row, 0, day_index(window, day_row))


def test_fraction_entry_is_taller_and_painted(window):
    press(window, "1/8=")
    window.np_dec_frac.click()
    press(window, "1+1=")
    window.tv_log.grab()
    QApplication.processEvents()
    plain = window.tv_log.visualRect(entry_index(window, 0, 0)).height()
    fraction = window.tv_log.visualRect(entry_index(window, 0, 1)).height()
    assert entry_index(window, 0, 1).data(RESULT_ROLE) == "1/8"
    assert fraction > plain


def test_history_is_grouped_by_day_newest_first(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=3), "3+3", "6")
    add_entry(window, now - timedelta(days=1), "2+2", "4")
    add_entry(window, now, "1+1", "2")
    labels = [day_index(window, row).data() for row in range(3)]
    assert labels[0] == f"Heute, {now:%d.%m.%Y}"
    assert labels[1] == f"Gestern, {now - timedelta(days=1):%d.%m.%Y}"
    assert labels[2].split(",")[0] in WEEKDAYS
    assert day_index(window, 0).data(COUNT_ROLE) == 1
    assert entry_index(window, 1, 0).data() == "2+2"
    assert entry_index(window, 1, 0).data(RESULT_ROLE) == "4"
    assert entry_index(window, 1, 0).data(BRANCH_ROLE) == "Grundrechner"


def test_history_shows_local_time(window):
    now = datetime.now()
    add_entry(window, now)
    assert entry_index(window, 0, 0).data(TIME_ROLE) == f"{now:%H:%M}"


def test_only_newest_day_is_open_by_default(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now)
    assert window.tv_log.isExpanded(day_index(window, 0)) is True
    assert window.tv_log.isExpanded(day_index(window, 1)) is False


def test_click_toggles_day_and_state_survives_refresh(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now)
    window._toggle_day(day_index(window, 1))
    window._toggle_day(day_index(window, 0))
    window.refresh_list()
    assert window.tv_log.isExpanded(day_index(window, 0)) is False
    assert window.tv_log.isExpanded(day_index(window, 1)) is True


def test_click_on_entry_loads_calculation_without_touching_days(window):
    press(window, "2+3=")
    window.on_np_clear_clicked()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "2+3"
    assert window.just_calculated is False
    assert window.day_states == {}


def test_real_mouse_click_loads_entry(window):
    press(window, "2+3=")
    window.on_np_clear_clicked()
    QApplication.processEvents()
    rect = window.tv_log.visualRect(entry_index(window, 0, 0))
    QTest.mouseClick(window.tv_log.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=rect.center())
    assert window.input_text == "2+3"


def test_click_on_day_header_toggles(window):
    add_entry(window, datetime.now())
    window._history_clicked(day_index(window, 0))
    assert window.tv_log.isExpanded(day_index(window, 0)) is False


def test_loaded_calculation_can_be_recalculated(window):
    press(window, "2+3=")
    window._history_clicked(entry_index(window, 0, 0))
    press(window, "=")
    assert history(window) == [("2+3", "5", 1), ("2+3", "5", 1)]


def test_loaded_calculation_can_be_extended(window):
    press(window, "2+3=")
    window._history_clicked(entry_index(window, 0, 0))
    press(window, "*2=")
    assert history(window)[-1] == ("2+3×2", "8", 1)


def test_click_loads_percent_calculation(window):
    press(window, "200")
    window.btn_prc_dazu.click()
    press(window, "19=")
    window.on_np_clear_clicked()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "200 %dazu 19"
    press(window, "=")
    assert history(window)[-1][1] == "238"


def test_click_removes_side_calculation_prefix(window):
    press(window, "6*7=")
    window.np_inherit.click()
    window._inherit_into(window.dsb_kreditbetrag_2)
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "6×7"


def test_click_replaces_stacked_fraction_display(window):
    press(window, "1/8=")
    window.np_dec_frac.click()
    window._history_clicked(entry_index(window, 0, 1))
    assert window.input_text == "1÷8"
    assert window.showing_fraction is False


def test_click_on_other_module_entry_only_shows_hint(window):
    window.te_grades.setPlainText("12")
    window.btn_grades.click()
    press(window, "9")
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "9"
    assert "nicht ins Rechenfeld" in window.status_bar.currentMessage()


def test_click_on_primes_entry_only_shows_hint(window, monkeypatch):
    values = iter([0, 10])
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (next(values), True))
    window._ask_primes()
    window._history_clicked(entry_index(window, 0, 0))
    assert "Primzahlen" in window.input_text
    assert "nicht ins Rechenfeld" in window.status_bar.currentMessage()


def test_answer_is_saved_as_number(window):
    press(window, "2-5=*2=")
    assert history(window)[-1] == ("(-3)×2", "-6", 1)
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "(-3)×2"


def test_history_paints_in_dark_palette_with_closed_days(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now, "-3/4", "-3/4")
    add_entry(window, now, "1,5", "1 1/2")
    window.tv_log.setPalette(make_palette(PALETTE_DARK))
    assert not window.tv_log.grab().isNull()


def test_l60_ten_thousand_entries_stay_fast(window):
    window.connection.executemany(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES (?, ?, 1);",
        [(f"{i}+1", str(i + 1)) for i in range(10000)],
    )
    window.connection.commit()
    start = time.perf_counter()
    window.refresh_list()
    window.tv_log.grab()
    assert time.perf_counter() - start < 0.5


def test_long_results_are_shortened_in_the_history(window, monkeypatch):
    values = iter([0, 1000000])
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (next(values), True))
    window._ask_primes()
    assert len(entry_index(window, 0, 0).data(RESULT_ROLE)) < 310
    assert entry_index(window, 0, 0).data(QtCore.Qt.ItemDataRole.ToolTipRole)
    assert history(window)[0][0] == "Primzahlen von 0 bis 1000000"


def test_primes_cancel(window, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (0, False))
    window._ask_primes()
    assert history(window) == []


def test_single_repayment_menu(window, monkeypatch):
    monkeypatch.setattr(
        QInputDialog,
        "getDouble",
        lambda _p, _t, label, *_a: (12000 if "Kredit" in label else 10, True),
    )
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (12, True))
    window._ask_single_repayment()
    assert history(window)[0][1] == "13200,00 € (Zinsen gesamt 1200,00 €)"


def test_single_repayment_cancel(window, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *_a, **_k: (0.0, False))
    window._ask_single_repayment()
    assert history(window) == []


def test_menu_switches_tabs(window):
    window.on_action_prozent_triggered()
    assert window.tabWidget.currentWidget() is window.tab_3
    window.on_action_noten_triggered()
    assert window.tabWidget.currentWidget() is window.tab_6
    window.on_action_it_triggered()
    assert window.tabWidget.currentWidget() is window.tab_4
    window.on_action_finanz_triggered()
    assert window.tabWidget.currentWidget() is window.tab_2


def test_menu_inserts_math_symbols(window):
    press(window, "2")
    window.actionPotenz.trigger()
    press(window, "3")
    assert window.input_text == "2^3"
    window.on_np_clear_clicked()
    window.actionQuadratwurzel.trigger()
    press(window, "9")
    window.actionFakult_t_n.trigger()
    assert window.input_text == "√9!"


def test_f40_clear_history_asks_first(window, monkeypatch):
    press(window, "1+1=")
    monkeypatch.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.No)
    window._clear_history()
    assert len(history(window)) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.Yes)
    window._clear_history()
    assert history(window) == []


def test_save_menu(window):
    window.on_action_speichern_triggered()
    assert window.is_saved is True


def test_new_branches_are_known(window):
    cursor = window.connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM REF_BRANCHES;")
    assert cursor.fetchone()[0] == 6


CHART_HISTORY = [(date(2026, 8, 20) + timedelta(days=i), 180.0 + i * 0.75) for i in range(60)]


def test_stock_button_fills_chart(window, monkeypatch):
    monkeypatch.setattr(
        FinanceCalculator,
        "get_stock_quote",
        lambda _self, symbol: CalculationResult(
            value=210.75, expression=f"Aktienkurs {symbol}", unit="€"
        ),
    )
    monkeypatch.setattr(
        FinanceCalculator, "get_stock_history", lambda _self, _symbol: CHART_HISTORY
    )
    window.btn_stocks.click()
    finish_background()
    assert window.stock_chart.symbol == "SAP.DE"
    assert window.stock_chart.history == CHART_HISTORY
    assert "Maximum" in window.stock_chart.accessibleDescription()


def chart_with(app, history):
    chart = StockChart()
    chart.resize(460, 300)
    if history:
        chart.set_history("SAP.DE", history)
    chart.show()
    app.processEvents()
    return chart


def test_chart_paints_empty_state(app):
    assert not chart_with(app, []).grab().isNull()


def test_chart_ticks_are_clean_and_enclose_prices(app):
    ticks = chart_with(app, CHART_HISTORY).ticks()
    assert ticks[0] <= 180 and ticks[-1] >= CHART_HISTORY[-1][1]
    assert all(tick % 5 == 0 for tick in ticks)


def test_chart_handles_flat_prices(app):
    flat = [(date(2026, 8, 20) + timedelta(days=i), 200.0) for i in range(5)]
    chart = chart_with(app, flat)
    assert len(chart.ticks()) >= 2
    assert not chart.grab().isNull()


def test_chart_handles_small_prices(app):
    small = [(date(2026, 8, 20) + timedelta(days=i), 0.5 + i * 0.01) for i in range(5)]
    assert not chart_with(app, small).grab().isNull()


def test_chart_hover_snaps_to_nearest_day_and_clears(app):
    chart = chart_with(app, CHART_HISTORY)
    QTest.mouseMove(chart, QPoint(200, 150))
    app.processEvents()
    assert chart.hover_index is not None
    assert not chart.grab().isNull()
    chart.leaveEvent(None)
    assert chart.hover_index is None


def test_chart_hover_tooltip_flips_at_right_edge(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.hover_index = len(CHART_HISTORY) - 1
    assert not chart.grab().isNull()


def test_chart_ignores_mouse_without_data(app):
    chart = chart_with(app, [])
    QTest.mouseMove(chart, QPoint(50, 50))
    app.processEvents()
    assert chart.hover_index is None


def test_chart_paints_dark(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.setPalette(make_palette(PALETTE_DARK))
    assert not chart.grab().isNull()


def test_all_tab_buttons_are_tiles(window):
    for name, symbol, title, example in TAB_TILES:
        button = getattr(window, name)
        assert button.text() == ""
        assert button.accessibleName() != ""
        texts = [label.text() for label in button.findChildren(QLabel)]
        assert texts[0] == symbol
        assert texts[2] == example
        assert "border-radius" in button.styleSheet()
        if name not in ("btn_credits", "btn_credit_2"):
            assert texts[1] == title


def test_tile_labels_let_clicks_through(window):
    for _button, *labels in window.tab_tiles:
        for label in labels:
            assert label.testAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_real_click_on_tile_triggers_the_button(window):
    window.tabWidget.setCurrentWidget(window.tab_6)
    window.te_grades.setPlainText("12")
    QApplication.processEvents()
    QTest.mouseClick(window.btn_grades, QtCore.Qt.MouseButton.LeftButton)
    assert history(window)[0][0] == "12"


def test_disabled_tile_has_own_look(window):
    assert window.btn_credits.isEnabled() is False
    assert "QPushButton:disabled" in window.btn_credits.styleSheet()
    assert window.tile_titles[window.btn_credits].isEnabled() is False


def test_credit_tile_keeps_accessible_name_in_sync(window):
    fill_credit(window, 12000, 10, 12, 0)
    assert window.btn_credits.accessibleName() == "Ratenhöhe berechnen"


def test_tiles_follow_the_theme(window):
    window._style_tiles()
    assert "border-radius" in window.btn_prc_dazu.styleSheet()


def finish_background():
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()


def test_network_button_is_locked_while_loading(window, monkeypatch):
    release = threading.Event()

    def slow_quote(_self, symbol):
        release.wait(5)
        return CalculationResult(value=1.0, expression=f"Aktienkurs {symbol}", unit="€")

    monkeypatch.setattr(FinanceCalculator, "get_stock_quote", slow_quote)
    monkeypatch.setattr(
        FinanceCalculator, "get_stock_history", lambda _self, _symbol: CHART_HISTORY
    )
    window.btn_stocks.click()
    assert window.btn_stocks.isEnabled() is False
    assert "geladen" in window.status_bar.currentMessage()
    release.set()
    finish_background()
    assert window.btn_stocks.isEnabled() is True
    assert len(history(window)) == 1


def test_result_after_closing_is_ignored(window, monkeypatch):
    monkeypatch.setattr(
        FinanceCalculator,
        "calculate",
        lambda _self, _src, amount, _target: CalculationResult(value=amount, expression="x"),
    )
    window.btn_currency_conversion.click()
    window.close()
    finish_background()
    assert window.connection is None


def test_failure_after_closing_shows_no_message(window, monkeypatch, warnings):
    def fail(*_args, **_kwargs):
        raise OSError

    monkeypatch.setattr(mod_finance, "urlopen", fail)
    window.dsb_src_amount.setValue(1)
    window.btn_currency_conversion.click()
    window.close()
    finish_background()
    assert warnings == []


def test_new_calculation_does_not_rebuild_history(window, monkeypatch):
    monkeypatch.setattr(window, "refresh_list", lambda: pytest.fail("rebuild"))
    press(window, "2+3=")
    press(window, "*2=")
    assert day_index(window, 0).data(COUNT_ROLE) == 2
    assert entry_index(window, 0, 0).data() == "5×2"
    assert entry_index(window, 0, 1).data() == "2+3"
    assert entry_index(window, 0, 0).data(BRANCH_ROLE) == "Grundrechner"
    assert "2" in window.status_calc_count.text()


def test_first_calculation_of_a_new_day_gets_own_group(window):
    add_entry(window, datetime.now() - timedelta(days=2))
    press(window, "2+3=")
    assert window.history_model.rowCount() == 2
    assert day_index(window, 0).data().startswith("Heute")
    assert window.tv_log.isExpanded(day_index(window, 0)) is True
    assert window.tv_log.isExpanded(day_index(window, 1)) is False


def test_closed_today_stays_closed_on_new_group(window):
    window.day_states[datetime.now().strftime("%Y-%m-%d")] = False
    press(window, "2+3=")
    assert window.tv_log.isExpanded(day_index(window, 0)) is False


def test_primes_display_is_limited(window, monkeypatch):
    values = iter([0, 1000000])
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (next(values), True))
    window._ask_primes()
    text = window.input_text
    assert len(text) < 2100
    assert text.endswith("…")
    assert "78498" in text


def test_short_primes_list_is_shown_in_full(window, monkeypatch):
    values = iter([10, 30])
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_k: (next(values), True))
    window._ask_primes()
    assert window.input_text.endswith("11, 13, 17, 19, 23, 29")


def test_credit_overflow_shows_message_instead_of_crash(window, warnings):
    fill_credit(window, 1000, 999.99, 1200, 0)
    window.btn_credits.click()
    assert "zu groß" in warnings[0]
    assert history(window) == []


def test_credit_rejects_meaningless_negative_result(window, warnings):
    fill_credit(window, 100000, 0, 120, 100)
    window.btn_credits.click()
    assert "kein sinnvolles Ergebnis" in warnings[0]
    assert history(window) == []


def test_unexpected_error_is_reported_without_crash(window):
    window._report_unexpected_error(ValueError, ValueError("x"), None)
    assert "ValueError: x" in window.status_bar.currentMessage()


def test_dec_frac_key_turns_number_into_fraction(window):
    press(window, "8")
    window.np_dec_frac.click()
    assert window.input_text == "8/1"


def test_calculation_continues_with_fraction(window):
    press(window, "8")
    window.np_dec_frac.click()
    press(window, "+2=")
    assert history(window)[0] == ("8/1+2", "10", 1)


def test_dec_frac_key_reduces_decimal_and_converts_back(window):
    press(window, "0,125")
    window.np_dec_frac.click()
    assert window.input_text == "1/8"
    window.np_dec_frac.click()
    assert window.input_text == "0,125"


def test_dec_frac_key_changes_only_the_last_number(window):
    press(window, "2+8")
    window.np_dec_frac.click()
    assert window.input_text == "2+8/1"


def test_fraction_counts_as_one_number_after_division(window):
    press(window, "3/0,125")
    window.np_dec_frac.click()
    assert window.input_text == "3÷1/8"
    press(window, "=")
    assert history(window)[0][1] == "24"


def test_sign_key_applies_to_whole_fraction(window):
    press(window, "0,5")
    window.np_dec_frac.click()
    window.np_minus_bracket.click()
    assert window.input_text == "−1/2"
    press(window, "=")
    assert history(window)[0][1] == "-0,5"


def test_dec_frac_key_without_number_warns(window, warnings):
    press(window, "2+")
    window.np_dec_frac.click()
    assert warnings
    assert window.input_text == "2+"


def test_dec_frac_key_rejects_zero_denominator(window, warnings):
    window._set_input("1/0")
    window.np_dec_frac.click()
    assert warnings


def test_dec_frac_key_converts_answer(window):
    press(window, "1/8=+")
    window.np_ans.click()
    window.np_dec_frac.click()
    assert window.input_text == "Ans+1/8"
    press(window, "=")
    assert history(window)[-1][1] == "0,25"


def test_dec_frac_key_needs_answer_for_ans(window, warnings):
    window.np_ans.click()
    window.np_dec_frac.click()
    assert warnings


def test_dec_frac_key_converts_negative_answer(window):
    press(window, "2-5=+")
    window.np_ans.click()
    window.np_dec_frac.click()
    assert window.input_text == "Ans+−3/1"


def test_menu_entry_uses_dec_frac_key(window):
    press(window, "8")
    window.actionUmwandlung_Dezimalbruch.trigger()
    assert window.input_text == "8/1"


def test_math_tab_has_no_dec_frac_tile(window):
    assert not hasattr(window, "btn_dec_frac")
    assert "btn_dec_frac" not in [name for name, *_rest in TAB_TILES]


def test_fraction_is_drawn_stacked_while_typing(window):
    press(window, "2+8")
    window.np_dec_frac.click()
    assert window.input_text == "2+8/1"
    assert shown_text(window) == f"2+{OBJECT_CHAR}"


def test_stacked_fraction_stays_functional(window):
    press(window, "8")
    window.np_dec_frac.click()
    press(window, "+2=")
    assert history(window)[0] == ("8/1+2", "10", 1)
    assert OBJECT_CHAR in shown_text(window)
    assert window.input_text == "8/1+2\n= 10"


def test_digits_extend_stacked_denominator(window):
    press(window, "8")
    window.np_dec_frac.click()
    press(window, "5")
    assert window.input_text == "8/15"
    assert shown_text(window) == OBJECT_CHAR


def test_back_key_edits_stacked_fraction(window):
    press(window, "8")
    window.np_dec_frac.click()
    window.np_back.click()
    assert window.input_text == "8/"
    assert shown_text(window) == OBJECT_CHAR
    window.np_back.click()
    assert window.input_text == "8"
    assert shown_text(window) == "8"


def test_mixed_number_result_is_stacked(window):
    press(window, "3/2=")
    window.np_dec_frac.click()
    assert window.input_text == "1,5 = 1 1/2"
    assert shown_text(window) == f"1,5 = 1 {OBJECT_CHAR}"


def test_operator_after_stacked_result_continues(window):
    press(window, "1/8=")
    window.np_dec_frac.click()
    press(window, "+1=")
    assert history(window)[-1] == ("0,125+1", "1,125", 1)


def test_theme_change_keeps_stacked_fraction(window):
    press(window, "8")
    window.np_dec_frac.click()
    window.apply_theme(window.settings.value("theme", "Hell"))
    assert window.input_text == "8/1"
    assert shown_text(window) == OBJECT_CHAR
    assert not window.te_eingabe.grab().isNull()


def test_clicked_history_entry_is_stacked_again(window):
    press(window, "8")
    window.np_dec_frac.click()
    press(window, "+2=")
    window.on_np_clear_clicked()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "8/1+2"
    assert shown_text(window) == f"{OBJECT_CHAR}+2"


def test_history_calculation_with_fraction_is_taller(window):
    press(window, "8")
    window.np_dec_frac.click()
    press(window, "+2=")
    window.on_np_clear_clicked()
    press(window, "1+1=")
    window.tv_log.grab()
    QApplication.processEvents()
    plain = window.tv_log.visualRect(entry_index(window, 0, 0)).height()
    with_fraction = window.tv_log.visualRect(entry_index(window, 0, 1)).height()
    assert with_fraction > plain


def test_stacked_fraction_image_is_not_scaled_and_has_a_bar(window):
    image_format = window._fraction_image("1", "8")
    document = window.te_eingabe.document()
    image = document.resource(
        QTextDocument.ResourceType.ImageResource.value, QtCore.QUrl(image_format.name())
    )
    ratio = window.te_eingabe.devicePixelRatioF()
    assert image.width() / ratio == image_format.width()
    assert image.height() / ratio == image_format.height()
    middle = window.te_eingabe.fontMetrics().height() + 2
    assert image.pixelColor(5, int(middle * ratio)).alpha() > 0
