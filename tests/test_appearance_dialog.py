import os

import pytest
from PyQt6 import QtGui, QtWidgets

from auslieferung.schemes import contrast_ratio, text_color_for
from mainwindow.appearance_dialog import (
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    Appearance,
    AppearanceDialog,
    checked_appearance,
    clamp_font_size,
    preview_stylesheet,
)

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected
START = Appearance("Arial", 14, "#1c1c1c")
DEFAULTS = Appearance("Verdana", 10, "#000000")


@pytest.fixture(scope="module")
def qt_app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def dialog(qt_app):
    created = AppearanceDialog(START, DEFAULTS)
    created.show()
    yield created
    created.hide()
    created.deleteLater()


@pytest.mark.parametrize(
    ("background", "expected"),
    [
        ("#000000", "#FFFFFF"),
        ("#FFFFFF", "#000000"),
        ("#1C1C1C", "#FFFFFF"),
        ("#ff9f0a", "#000000"),
        ("#0000FF", "#FFFFFF"),
        ("#FFFF00", "#000000"),
        ("#808080", "#000000"),
    ],
)
def test_text_color_for_picks_higher_contrast(background, expected):
    assert text_color_for(background) == expected


def test_text_color_for_rejects_invalid_color():
    with pytest.raises(ValueError):
        text_color_for("rot")
    with pytest.raises(ValueError):
        text_color_for("#12345")


def test_contrast_ratio_black_on_white():
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21)
    assert contrast_ratio("#FFFFFF", "#FFFFFF") == pytest.approx(1)


def test_clamp_font_size():
    assert (MIN_FONT_SIZE, MAX_FONT_SIZE) == (10, 32)
    assert clamp_font_size(4) == 10
    assert clamp_font_size(99) == 32
    assert clamp_font_size(18) == 18


def test_checked_appearance_repairs_size_and_color(qt_app):
    assert checked_appearance(Appearance("Arial", 50, "kaputt")) == Appearance(
        "Arial", MAX_FONT_SIZE, "#000000"
    )
    assert checked_appearance(Appearance(" ", 12, "#abcdef")).family


def test_preview_stylesheet_scales_with_the_font_size():
    small = preview_stylesheet(Appearance("Arial", 10, "#FFFFFF"))
    large = preview_stylesheet(Appearance("Arial", 20, "#FFFFFF"))
    assert "font-size: 10pt" in small
    assert "font-size: 20pt" in large
    assert "font-size: 28px" in small
    assert "font-size: 56px" in large
    assert "color: #000000" in small


def test_dialog_shows_current_appearance(dialog):
    assert dialog.windowTitle() == "Darstellung"
    assert dialog.appearance() == Appearance("Arial", 14, "#1C1C1C")
    assert dialog.defaults() == Appearance("Verdana", 10, "#000000")
    assert dialog.spn_size.minimum() == MIN_FONT_SIZE
    assert dialog.spn_size.maximum() == MAX_FONT_SIZE
    assert dialog.lbl_background.text() == "#1C1C1C"
    assert "font-size: 14pt" in dialog.frm_preview.styleSheet()
    assert "Übernehmen" in dialog.lbl_preview_hint.text()


def test_choices_change_only_the_preview(dialog, monkeypatch):
    monkeypatch.setattr(
        QtWidgets.QColorDialog, "getColor", lambda *args: QtGui.QColor("#336699")
    )
    app_font = QtWidgets.QApplication.font()
    dialog_sheet = dialog.styleSheet()
    dialog.spn_size.setValue(20)
    dialog.cmb_font.currentFontChanged.emit(QtGui.QFont("Verdana"))
    dialog.btn_background.click()

    assert dialog.appearance() == Appearance("Verdana", 20, "#336699")
    preview = dialog.frm_preview.styleSheet()
    assert "font-size: 20pt" in preview
    assert "background: #336699" in preview
    assert "color: #FFFFFF" in preview
    assert QtWidgets.QApplication.font() == app_font
    assert dialog.styleSheet() == dialog_sheet


def test_apply_accepts(dialog):
    dialog.spn_size.setValue(18)
    dialog.btn_apply.click()
    assert dialog.result() == ACCEPTED
    assert dialog.appearance().size == 18


def test_cancel_rejects(dialog):
    dialog.set_family("Courier New")
    dialog.btn_cancel.click()
    assert dialog.result() == REJECTED


def test_reset_puts_defaults_into_the_preview(dialog):
    dialog.spn_size.setValue(30)
    dialog.set_background("#FFFFFF")
    dialog.btn_reset.click()

    assert dialog.appearance() == Appearance(DEFAULTS.family, 10, "#000000")
    assert dialog.spn_size.value() == 10
    assert dialog.lbl_background.text() == "#000000"
    assert "font-size: 10pt" in dialog.frm_preview.styleSheet()
    assert dialog.isVisible()


def test_size_is_limited_to_range(dialog):
    dialog.spn_size.setValue(40)
    assert dialog.appearance().size == MAX_FONT_SIZE
    dialog.spn_size.setValue(4)
    assert dialog.appearance().size == MIN_FONT_SIZE


def test_cancelled_color_dialog_keeps_background(dialog, monkeypatch):
    monkeypatch.setattr(QtWidgets.QColorDialog, "getColor", lambda *args: QtGui.QColor())
    dialog.btn_background.click()

    assert dialog.appearance().background == "#1C1C1C"


def test_light_background_gets_dark_text(dialog):
    dialog.set_background("#ffffff")

    assert dialog.appearance().background == "#FFFFFF"
    assert "color: #000000" in dialog.frm_preview.styleSheet()


def test_invalid_start_color_falls_back_to_black(qt_app):
    created = AppearanceDialog(Appearance("Arial", 50, "kaputt"), DEFAULTS)
    try:
        assert created.appearance() == Appearance("Arial", MAX_FONT_SIZE, "#000000")
    finally:
        created.deleteLater()


@pytest.mark.parametrize("points", [24, 32])
def test_buttons_are_not_cut_with_large_font(qt_app, points):
    created = AppearanceDialog(Appearance("Arial", points, "#000000"), DEFAULTS)
    created.setStyleSheet(f"QWidget {{ font-size: {points}pt; }}")
    created.show()
    try:
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        for button in (created.btn_reset, created.btn_cancel, created.btn_apply):
            lines = button.text().split("\n")
            metrics = button.fontMetrics()
            widest = max(metrics.horizontalAdvance(line) for line in lines)
            assert button.width() > widest, button.text()
            assert button.height() > metrics.height() * len(lines), button.text()
    finally:
        created.deleteLater()
