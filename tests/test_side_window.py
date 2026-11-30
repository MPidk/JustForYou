"""Nebenrechnung: Ort im freien Teil der Modulspalte und feststehendes Rechenfeld."""

import pytest
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import QPoint, QRect

from eingabemodul.side_calculator import ELLIPSIS, SideCalculatorDialog
from mainwindow import mainwindow
from mainwindow.module_page import PAGE_SPACING

MOD_PERCENT = "mod_percent"
MOD_GRADES = "mod_grades"
MOD_FINANCE = "mod_finance"
LARGE = (1920, 1080)
SMALL = (1366, 768)
WHOLE_NUMBERS = "Erlaubt: nur ganze Zahlen."


def settle(times=8):
    for _ in range(times):
        QtWidgets.QApplication.processEvents()


def sized_window(make_window, size):
    window = make_window()
    window.showNormal()
    window.resize(*size)
    settle(20)
    return window


def in_area(window, widget):
    """Rechteck von ``widget`` in Koordinaten des Modulstapels."""
    area = window.stk_modules
    return QRect(widget.mapTo(area, QPoint(0, 0)), widget.size())


def open_side(window, monkeypatch, module, function, choices=()):
    """Nebenrechnung über „Nebenrechnung“ öffnen; Lage und Zustand beim Öffnen."""
    seen = {}

    def run(side):
        area = window.stk_modules
        corner = area.mapFromGlobal(side.geometry().topLeft())
        seen["rect"] = QRect(corner, side.size())
        seen["frameless"] = bool(side.windowFlags() & QtCore.Qt.WindowType.FramelessWindowHint)
        seen["dimmed"] = window.dim_overlay.isVisible()
        seen["overlay"] = window.dim_overlay.geometry()
        return side.result()

    monkeypatch.setattr(SideCalculatorDialog, "exec", run)
    window.show_module(module)
    settle()
    window.start_function(module, window.modules[module].function(function))
    for index in choices:
        assert window.input_panel.choose(index)
    settle()
    window.input_panel.btn_side.click()
    assert seen, "Nebenrechnung wurde nicht geöffnet"
    return seen


def last_button_bottom(window, module):
    page = window.module_pages[module]
    buttons = list(page.buttons.values())
    assert buttons
    return max(in_area(window, button).bottom() + 1 for button in buttons)


def test_side_calculation_starts_below_the_function_buttons(make_window, monkeypatch):
    window = sized_window(make_window, LARGE)
    seen = open_side(window, monkeypatch, MOD_GRADES, "notenauswertung")

    area = window.stk_modules
    rect = seen["rect"]
    assert seen["frameless"]
    assert seen["dimmed"]
    assert seen["overlay"] == window.rect()
    assert not window.dim_overlay.isVisible()
    assert rect.top() == last_button_bottom(window, MOD_GRADES) + PAGE_SPACING
    assert rect.bottom() <= area.height() - mainwindow.SIDE_MARGIN
    assert rect.left() >= 0
    assert rect.right() < area.width()
    assert abs(rect.center().x() - area.width() // 2) <= 1


@pytest.mark.parametrize("size", [LARGE, (1600, 900), SMALL])
def test_side_calculation_moves_up_when_the_free_part_is_too_small(
    make_window, monkeypatch, size
):
    window = sized_window(make_window, size)
    seen = open_side(window, monkeypatch, MOD_PERCENT, "prozent_dazu")

    area = window.stk_modules
    rect = seen["rect"]
    below_buttons = last_button_bottom(window, MOD_PERCENT) + PAGE_SPACING
    room = area.height() - mainwindow.SIDE_MARGIN - below_buttons
    assert rect.height() > room
    assert rect.top() < below_buttons
    assert rect.top() >= mainwindow.SIDE_MARGIN
    if rect.height() <= area.height() - 2 * mainwindow.SIDE_MARGIN:
        assert rect.bottom() + 1 == area.height() - mainwindow.SIDE_MARGIN


def test_side_calculation_lies_on_the_stock_chart_in_the_finance_module(
    make_window, monkeypatch
):
    window = sized_window(make_window, LARGE)
    seen = open_side(window, monkeypatch, MOD_FINANCE, "waehrung", choices=(0, 1))

    chart = in_area(window, window.charts[MOD_FINANCE])
    rect = seen["rect"]
    assert rect.top() == chart.top()
    assert rect.top() > last_button_bottom(window, MOD_FINANCE)
    assert chart.contains(rect.center())


def test_side_calculation_without_free_part_in_finance_stays_in_the_column(
    make_window, monkeypatch
):
    window = sized_window(make_window, SMALL)
    seen = open_side(window, monkeypatch, MOD_FINANCE, "waehrung", choices=(0, 1))

    rect = seen["rect"]
    chart = in_area(window, window.charts[MOD_FINANCE])
    assert rect.top() <= chart.top()
    assert rect.intersects(chart)
    assert rect.top() >= mainwindow.SIDE_MARGIN


def test_free_top_is_below_the_buttons_or_on_the_extra_area(make_window):
    window = sized_window(make_window, LARGE)
    for key, page in window.module_pages.items():
        window.show_module(key)
        settle()
        free = QPoint(0, page.free_top())
        free_in_area = page.mapTo(window.stk_modules, free).y()
        if key in window.charts:
            chart = window.charts[key]
            assert page.wdg_extra is chart
            assert free_in_area == in_area(window, chart).top()
        else:
            assert page.wdg_extra is None
            assert free_in_area > last_button_bottom(window, key), key


@pytest.fixture
def make_side(app):
    created = []

    def make(validate=None):
        dialog = SideCalculatorDialog(validate=validate)
        dialog.show()
        settle()
        created.append(dialog)
        return dialog

    yield make
    for dialog in created:
        dialog.hide()
        dialog.deleteLater()


def layout_of(dialog):
    """Lage von Rechenfeld, Tasten und Knöpfen sowie die Fenstergröße."""
    return (
        dialog.le_expression.geometry(),
        dialog.frm_keypad.geometry(),
        dialog.btn_discard.geometry(),
        dialog.btn_take.geometry(),
        dialog.size(),
    )


def whole_numbers(value):
    return "" if value == value.to_integral_value() else WHOLE_NUMBERS


@pytest.mark.parametrize(
    ("text", "result_shown", "error_shown"),
    [
        ("12+3", False, False),
        ("12+3x", False, True),
        ("12+3=", True, False),
        ("5÷2=", True, True),
        ("=", False, True),
        ("(1+", False, False),
    ],
)
def test_calculation_field_stays_in_place(make_side, text, result_shown, error_shown):
    dialog = make_side(whole_numbers)
    before = layout_of(dialog)
    dialog.type_text(text)
    settle()
    assert bool(dialog.lbl_result.text()) == result_shown
    assert dialog.lbl_error.isVisible() == error_shown
    assert layout_of(dialog) == before
    dialog.clear()
    settle()
    assert layout_of(dialog) == before


def test_result_and_error_rows_keep_their_height(make_side):
    dialog = make_side(whole_numbers)
    result = dialog.lbl_result.height()
    error = dialog.lbl_error.height()
    assert result >= dialog.lbl_result.fontMetrics().height()
    assert error >= 2 * dialog.lbl_error.fontMetrics().height()
    dialog.type_text("5÷2=")
    settle()
    assert (dialog.lbl_result.height(), dialog.lbl_error.height()) == (result, error)
    assert dialog.lbl_result.heightForWidth(dialog.lbl_result.width()) <= result
    assert dialog.lbl_error.heightForWidth(dialog.lbl_error.width()) <= error


def test_long_error_is_shortened_and_shown_in_full_as_tooltip(make_side):
    reason = "Dieser Grund ist absichtlich sehr lang. " * 12
    dialog = make_side(lambda _value: reason)
    before = layout_of(dialog)
    dialog.type_text("1+1=")
    settle()
    label = dialog.lbl_error
    assert label.isVisible()
    assert label.text().endswith(ELLIPSIS)
    assert reason.strip() in label.toolTip()
    assert label.heightForWidth(label.width()) <= label.height()
    assert layout_of(dialog) == before
    dialog.clear()
    assert label.toolTip() == ""


def test_short_error_is_shown_unchanged(make_side):
    dialog = make_side()
    dialog.type_text("x")
    assert dialog.lbl_error.text() == "„x“ ist im Grundrechner nicht möglich."
    assert dialog.lbl_error.toolTip() == dialog.lbl_error.text()


def test_long_error_before_showing_is_shortened_once_shown(app):
    reason = "Dieser Grund ist absichtlich sehr lang. " * 12
    dialog = SideCalculatorDialog(validate=lambda _value: reason)
    try:
        dialog.type_text("1+1=")
        assert reason.strip() in dialog.lbl_error.text()
        dialog.show()
        settle()
        label = dialog.lbl_error
        assert label.text().endswith(ELLIPSIS)
        assert label.heightForWidth(label.width()) <= label.height()
        assert reason.strip() in label.toolTip()
    finally:
        dialog.hide()
        dialog.deleteLater()
