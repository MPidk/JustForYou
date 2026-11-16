"""Darstellungsdialog: Schriftart, Schriftgröße und Hintergrundfarbe (Kap. 7.2)."""

import re
from dataclasses import dataclass
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 32
BLACK = "#000000"
WHITE = "#FFFFFF"
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
PREVIEW_TEXT = "Vorschau: Zinssatz 10 % · Rate 1054,99 € · 0123456789"


@dataclass(frozen=True)
class Appearance:
    """Darstellung aller Fenster: Schriftfamilie, Schriftgröße in pt, Hintergrund als #RRGGBB."""

    family: str
    size: int
    background: str


def clamp_font_size(size: int) -> int:
    return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size)))


def normalize_color(color: str) -> str:
    """Prüft eine Farbe im Format #RRGGBB und gibt sie in Großbuchstaben zurück."""
    if HEX_COLOR.fullmatch(color.strip()) is None:
        raise ValueError(f"Farbe muss als #RRGGBB angegeben werden, nicht {color!r}.")
    return color.strip().upper()


def relative_luminance(color: str) -> float:
    """Relative Leuchtdichte nach WCAG 2 (0 = Schwarz, 1 = Weiß)."""
    value = normalize_color(color)

    def linear(channel: str) -> float:
        share = int(channel, 16) / 255
        return share / 12.92 if share <= 0.04045 else ((share + 0.055) / 1.055) ** 2.4

    red, green, blue = linear(value[1:3]), linear(value[3:5]), linear(value[5:7])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    """Kontrastverhältnis zweier Farben nach WCAG 2 (1 bis 21)."""
    light, dark = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def text_color_for(background: str) -> str:
    """Schwarz oder Weiß, je nachdem, was auf ``background`` besser lesbar ist."""
    if contrast_ratio(background, BLACK) >= contrast_ratio(background, WHITE):
        return BLACK
    return WHITE


class AppearanceDialog(QtWidgets.QDialog):
    """
    Dialog für Schriftart, Schriftgröße (10–32 pt) und Hintergrundfarbe.

    ``previewed`` meldet jede Änderung sofort, damit das Hauptfenster eine
    Vorschau auf alle offenen Fenster anwenden kann. Bei „Abbrechen“ wird
    die ursprüngliche Darstellung noch einmal gemeldet.
    """

    previewed = QtCore.pyqtSignal(object)

    def __init__(self, appearance: Appearance, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dlg_appearance")
        self.setWindowTitle("Darstellung")
        self.setMinimumWidth(460)
        self._family = appearance.family
        try:
            self._background = normalize_color(appearance.background)
        except ValueError:
            self._background = BLACK
        self._original = Appearance(
            self._family, clamp_font_size(appearance.size), self._background
        )
        self._build(self._original)
        self._update_preview(announce=False)
        self.cmb_font.currentFontChanged.connect(self._font_changed)
        self.spn_size.valueChanged.connect(self._size_changed)

    def _build(self, appearance: Appearance) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.cmb_font = QtWidgets.QFontComboBox()
        self.cmb_font.setObjectName("cmb_font")
        self.cmb_font.setCurrentFont(QtGui.QFont(appearance.family))
        self.cmb_font.setMinimumHeight(40)
        form.addRow("Schriftart:", self.cmb_font)

        self.spn_size = QtWidgets.QSpinBox()
        self.spn_size.setObjectName("spn_size")
        self.spn_size.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
        self.spn_size.setSuffix(" pt")
        self.spn_size.setValue(appearance.size)
        self.spn_size.setMinimumHeight(40)
        form.addRow("Schriftgröße:", self.spn_size)

        color_row = QtWidgets.QHBoxLayout()
        self.lbl_background = QtWidgets.QLabel()
        self.lbl_background.setObjectName("lbl_background")
        self.lbl_background.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.lbl_background.setMinimumSize(120, 40)
        self.btn_background = QtWidgets.QPushButton("Farbe wählen …")
        self.btn_background.setObjectName("btn_background")
        self.btn_background.setMinimumHeight(44)
        self.btn_background.clicked.connect(self.choose_background)
        color_row.addWidget(self.lbl_background, 1)
        color_row.addWidget(self.btn_background)
        form.addRow("Hintergrundfarbe:", color_row)
        layout.addLayout(form)

        self.lbl_preview = QtWidgets.QLabel(PREVIEW_TEXT)
        self.lbl_preview.setObjectName("lbl_preview")
        self.lbl_preview.setWordWrap(True)
        self.lbl_preview.setMinimumHeight(64)
        layout.addWidget(self.lbl_preview, 1)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.btn_cancel = QtWidgets.QPushButton("Abbrechen")
        self.btn_cancel.setObjectName("btn_cancel")
        self.btn_cancel.setMinimumHeight(44)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setObjectName("btn_ok")
        self.btn_ok.setProperty("role", "primary")
        self.btn_ok.setMinimumHeight(44)
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_ok)
        layout.addLayout(buttons)

    def appearance(self) -> Appearance:
        return Appearance(self._family, self.spn_size.value(), self._background)

    def set_family(self, family: str) -> None:
        self.cmb_font.blockSignals(True)
        self.cmb_font.setCurrentFont(QtGui.QFont(family))
        self.cmb_font.blockSignals(False)
        self._family = family
        self._update_preview()

    def set_background(self, color: str) -> None:
        self._background = normalize_color(color)
        self._update_preview()

    def choose_background(self) -> None:
        color = QtWidgets.QColorDialog.getColor(
            QtGui.QColor(self._background), self, "Hintergrundfarbe wählen"
        )
        if color.isValid():
            self.set_background(color.name())

    def _font_changed(self, font: QtGui.QFont) -> None:
        self._family = font.family()
        self._update_preview()

    def _size_changed(self) -> None:
        self._update_preview()

    def _update_preview(self, announce: bool = True) -> None:
        current = self.appearance()
        text = text_color_for(current.background)
        family = current.family.replace('"', "")
        self.lbl_background.setText(current.background)
        self.lbl_background.setStyleSheet(
            f"QLabel {{ background: {current.background}; color: {text};"
            f" border: 1px solid #808080; border-radius: 8px; }}"
        )
        self.lbl_preview.setStyleSheet(
            f'QLabel {{ font-family: "{family}"; font-size: {current.size}pt;'
            f" background: {current.background}; color: {text};"
            f" border: 1px solid #808080; border-radius: 10px; padding: 12px; }}"
        )
        if announce:
            self.previewed.emit(current)

    @override
    def reject(self) -> None:
        if self.appearance() != self._original:
            self.previewed.emit(self._original)
        super().reject()
