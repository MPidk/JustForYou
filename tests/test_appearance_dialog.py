import os

import pytest
from PyQt6 import QtGui, QtWidgets

from mainwindow.appearance_dialog import (
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    Appearance,
    AppearanceDialog,
    clamp_font_size,
    contrast_ratio,
    text_color_for,
)

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected
START = Appearance("Arial", 14, "#1c1c1c")


@pytest.fixture(scope="module")
def qt_app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def dialog(qt_app):
    created = AppearanceDialog(START)
    previews = []
    created.previewed.connect(previews.append)
    created.previews = previews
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


def test_dialog_shows_current_appearance(dialog):
    assert dialog.windowTitle() == "Darstellung"
    assert dialog.appearance() == Appearance("Arial", 14, "#1C1C1C")
    assert dialog.spn_size.minimum() == MIN_FONT_SIZE
    assert dialog.spn_size.maximum() == MAX_FONT_SIZE
    assert dialog.lbl_background.text() == "#1C1C1C"
    assert dialog.previews == []


def test_dialog_returns_chosen_values(dialog, monkeypatch):
    monkeypatch.setattr(
        QtWidgets.QColorDialog, "getColor", lambda *args: QtGui.QColor("#336699")
    )
    dialog.spn_size.setValue(20)
    dialog.cmb_font.currentFontChanged.emit(QtGui.QFont("Verdana"))
    dialog.btn_background.click()

    chosen = Appearance("Verdana", 20, "#336699")
    assert dialog.appearance() == chosen
    assert dialog.previews[-1] == chosen
    assert "font-size: 20pt" in dialog.lbl_preview.styleSheet()
    assert "color: #FFFFFF" in dialog.lbl_preview.styleSheet()
    dialog.btn_ok.click()
    assert dialog.result() == ACCEPTED


def test_size_is_limited_to_range(dialog):
    dialog.spn_size.setValue(40)
    assert dialog.appearance().size == MAX_FONT_SIZE
    dialog.spn_size.setValue(4)
    assert dialog.appearance().size == MIN_FONT_SIZE


def test_cancelled_color_dialog_keeps_background(dialog, monkeypatch):
    monkeypatch.setattr(QtWidgets.QColorDialog, "getColor", lambda *args: QtGui.QColor())
    dialog.btn_background.click()

    assert dialog.appearance().background == "#1C1C1C"
    assert dialog.previews == []


def test_light_background_gets_dark_text(dialog):
    dialog.set_background("#ffffff")

    assert dialog.appearance().background == "#FFFFFF"
    assert "color: #000000" in dialog.lbl_preview.styleSheet()


def test_cancel_reports_original_appearance(dialog):
    dialog.set_family("Courier New")
    dialog.spn_size.setValue(24)
    dialog.btn_cancel.click()

    assert dialog.result() == REJECTED
    assert dialog.previews[-1] == Appearance("Arial", 14, "#1C1C1C")


def test_invalid_start_color_falls_back_to_black(qt_app):
    created = AppearanceDialog(Appearance("Arial", 50, "kaputt"))
    try:
        assert created.appearance() == Appearance("Arial", MAX_FONT_SIZE, "#000000")
    finally:
        created.deleteLater()
