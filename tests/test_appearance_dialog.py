import os

import pytest
from PyQt6 import QtGui, QtWidgets

from auslieferung.schemes import (
    DARK,
    DEFAULT_SCHEME,
    LIGHT,
    SCHEMES,
    contrast_ratio,
    key_colors,
    schemes_for,
    text_color_for,
)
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
START = Appearance("Arial", 14, "blau")
DEFAULTS = Appearance("Verdana", 10, DEFAULT_SCHEME)
ORANGE = SCHEMES[0]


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


def test_checked_appearance_repairs_size_and_scheme(qt_app):
    assert checked_appearance(Appearance("Arial", 50, "kaputt")) == Appearance(
        "Arial", MAX_FONT_SIZE, DEFAULT_SCHEME
    )
    assert checked_appearance(Appearance(" ", 12, "blau")).family


def test_checked_appearance_keeps_only_released_schemes(qt_app):
    released = schemes_for(["rot", "blau"])

    assert checked_appearance(Appearance("Arial", 12, "blau"), released).scheme == "blau"
    assert checked_appearance(Appearance("Arial", 12, "orange"), released).scheme == "rot"


def test_preview_stylesheet_scales_with_the_font_size():
    small = preview_stylesheet(Appearance("Arial", 10), ORANGE, LIGHT)
    large = preview_stylesheet(Appearance("Arial", 20), ORANGE, LIGHT)
    assert "font-size: 10pt" in small
    assert "font-size: 20pt" in large
    assert "font-size: 28px" in small
    assert "font-size: 56px" in large
    assert "color: #000000" in small


@pytest.mark.parametrize("theme", [DARK, LIGHT])
def test_preview_stylesheet_shows_background_and_accent_of_the_scheme(theme):
    scheme = schemes_for(["nachtblau"])[0]
    sheet = preview_stylesheet(Appearance("Arial", 10, scheme.key), scheme, theme)
    accent = key_colors(scheme.accent(theme))

    assert f"background: {scheme.background(theme)};" in sheet
    assert f'[role="op"] {{ color: {accent.label}; background: {accent.base}; }}' in sheet
    assert "#FF9F0A" not in sheet


def test_dialog_shows_current_appearance(dialog):
    assert dialog.windowTitle() == "Darstellung"
    assert dialog.appearance() == Appearance("Arial", 14, "blau")
    assert dialog.defaults() == Appearance("Verdana", 10, DEFAULT_SCHEME)
    assert dialog.spn_size.minimum() == MIN_FONT_SIZE
    assert dialog.spn_size.maximum() == MAX_FONT_SIZE
    assert dialog.cmb_scheme.currentText() == "Blau"
    assert "font-size: 14pt" in dialog.frm_preview.styleSheet()
    assert "Übernehmen" in dialog.lbl_preview_hint.text()


def test_dialog_offers_all_schemes_without_a_color_picker(dialog):
    titles = [dialog.cmb_scheme.itemText(i) for i in range(dialog.cmb_scheme.count())]

    assert titles == [scheme.title for scheme in SCHEMES]
    assert all(not dialog.cmb_scheme.itemIcon(i).isNull() for i in range(len(titles)))
    assert dialog.findChildren(QtWidgets.QColorDialog) == []
    assert not hasattr(dialog, "btn_background")


def test_dialog_offers_only_released_schemes(qt_app):
    released = schemes_for(["gruen", "rot"])
    created = AppearanceDialog(Appearance("Arial", 12, "blau"), DEFAULTS, schemes=released)
    try:
        titles = [created.cmb_scheme.itemText(i) for i in range(created.cmb_scheme.count())]
        assert titles == ["Grün", "Rot"]
        assert created.appearance().scheme == "gruen"
        assert created.defaults().scheme == "gruen"
        with pytest.raises(ValueError, match="nicht freigegeben"):
            created.set_scheme("blau")
    finally:
        created.deleteLater()


def test_choices_change_only_the_preview(dialog):
    app_font = QtWidgets.QApplication.font()
    dialog_sheet = dialog.styleSheet()
    dialog.spn_size.setValue(20)
    dialog.cmb_font.currentFontChanged.emit(QtGui.QFont("Verdana"))
    dialog.cmb_scheme.setCurrentIndex(dialog.cmb_scheme.findData("gruen"))

    assert dialog.appearance() == Appearance("Verdana", 20, "gruen")
    preview = dialog.frm_preview.styleSheet()
    assert "font-size: 20pt" in preview
    assert key_colors(schemes_for(["gruen"])[0].dark_accent).base in preview
    assert QtWidgets.QApplication.font() == app_font
    assert dialog.styleSheet() == dialog_sheet


def test_light_theme_previews_the_light_half(qt_app):
    created = AppearanceDialog(Appearance("Arial", 12, DEFAULT_SCHEME), DEFAULTS, theme=LIGHT)
    try:
        preview = created.frm_preview.styleSheet()
        assert f"background: {ORANGE.light_background};" in preview
        assert ORANGE.light_accent in preview
        assert "color: #000000" in preview
    finally:
        created.deleteLater()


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
    dialog.set_scheme("rot")
    dialog.btn_reset.click()

    assert dialog.appearance() == Appearance(DEFAULTS.family, 10, DEFAULT_SCHEME)
    assert dialog.spn_size.value() == 10
    assert dialog.cmb_scheme.currentText() == "Orange"
    preview = dialog.frm_preview.styleSheet()
    assert "font-size: 10pt" in preview
    assert ORANGE.dark_accent in preview
    assert dialog.isVisible()


def test_size_is_limited_to_range(dialog):
    dialog.spn_size.setValue(40)
    assert dialog.appearance().size == MAX_FONT_SIZE
    dialog.spn_size.setValue(4)
    assert dialog.appearance().size == MIN_FONT_SIZE


def test_invalid_start_scheme_falls_back_to_the_default(qt_app):
    created = AppearanceDialog(Appearance("Arial", 50, "kaputt"), DEFAULTS)
    try:
        assert created.appearance() == Appearance("Arial", MAX_FONT_SIZE, DEFAULT_SCHEME)
    finally:
        created.deleteLater()


@pytest.mark.parametrize("points", [24, 32])
def test_buttons_are_not_cut_with_large_font(qt_app, points):
    created = AppearanceDialog(Appearance("Arial", points), DEFAULTS)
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
