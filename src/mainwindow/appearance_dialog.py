"""Darstellungsdialog: Schriftart, Schriftgröße und Hintergrundfarbe (Kap. 7.2)."""

import re
from dataclasses import dataclass

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.widgets import SOFT_HYPHEN, ButtonGrid, make_button, make_key

MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 32
BASE_FONT_SIZE = 10
BLACK = "#000000"
WHITE = "#FFFFFF"
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
PREVIEW_TEXT = "Zinssatz 10 % · Rate 1054,99 € · 0123456789"
PREVIEW_DISPLAY = "1054,99"
PREVIEW_KEYS = (
    ("btn_preview_7", "7", "digit"),
    ("btn_preview_8", "8", "digit"),
    ("btn_preview_9", "9", "digit"),
    ("btn_preview_plus", "+", "op"),
    ("btn_preview_equals", "=", "op"),
)
DISPLAY_FONT = "DSEG7 Classic"
DISPLAY_PIXELS = 28
KEY_PIXELS = 26
BUTTON_PIXELS = 17


@dataclass(frozen=True)
class Appearance:
    """Darstellung aller Fenster: Schriftfamilie, Schriftgröße in pt, Hintergrund als #RRGGBB."""

    family: str
    size: int
    background: str


def clamp_font_size(size: int) -> int:
    """Schriftgröße auf den erlaubten Bereich begrenzen."""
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


def checked_appearance(appearance: Appearance) -> Appearance:
    """Darstellung mit gültiger Größe und Farbe; leere Schriftart wird die aktuelle Schrift."""
    family = appearance.family.strip() or QtWidgets.QApplication.font().family()
    try:
        background = normalize_color(appearance.background)
    except ValueError:
        background = BLACK
    return Appearance(family, clamp_font_size(appearance.size), background)


def _pixels(base: int, size: int) -> int:
    """Pixelgröße wie im Stylesheet des Hauptfensters: wächst mit der Schriftgröße mit."""
    return max(1, round(base * clamp_font_size(size) / BASE_FONT_SIZE))


def _family(family: str) -> str:
    return family.replace('"', "").replace("\\", "").replace(";", "").strip() or "sans-serif"


def preview_stylesheet(appearance: Appearance) -> str:
    """
    Stylesheet nur für den Vorschaubereich des Dialogs.

    Hintergrund, Schriftart und Schriftgröße wirken hier so, wie sie nach
    „Übernehmen“ im Programm wirken; Größen in px wachsen im selben Verhältnis
    mit wie im Hauptfenster (10 pt = 100 %).
    """
    background = normalize_color(appearance.background)
    text = text_color_for(background)
    family = _family(appearance.family)
    display_family = DISPLAY_FONT if DISPLAY_FONT in QtGui.QFontDatabase.families() else family
    size = clamp_font_size(appearance.size)
    return (
        f"QFrame#frm_preview {{ background: {background}; border: 1px solid #808080;"
        " border-radius: 12px; }\n"
        f'QFrame#frm_preview QLabel {{ font-family: "{family}"; font-size: {size}pt;'
        f" color: {text}; background: transparent; border: none; }}\n"
        f'QFrame#frm_preview QLabel#lbl_preview_display {{ font-family: "{display_family}";'
        f" font-size: {_pixels(DISPLAY_PIXELS, size)}px; color: #FF9F0A; background: #000000;"
        " border: 3px solid #000000; border-bottom-color: #3D3D3D; border-radius: 12px;"
        " padding: 6px 12px; }\n"
        f'QFrame#frm_preview QPushButton {{ font-family: "{family}";'
        f" font-size: {_pixels(KEY_PIXELS, size)}px; font-weight: 500; color: #FFFFFF;"
        " background: #333333; border: 2px solid #0A0A0A; border-radius: 12px;"
        " padding: 0px 6px; }\n"
        'QFrame#frm_preview QPushButton[role="op"] { color: #1C1C1C; background: #FF9F0A; }\n'
        "QFrame#frm_preview QPushButton#btn_preview_tool"
        f" {{ font-size: {_pixels(BUTTON_PIXELS, size)}px; color: #FF9F0A; font-weight: 600; }}"
    )


class AppearanceDialog(QtWidgets.QDialog):
    """
    Dialog für Schriftart, Schriftgröße (10–32 pt) und Hintergrundfarbe.

    Jede Auswahl ändert nur den Vorschaubereich im Dialog. „Zurücksetzen“ setzt
    die Felder auf ``defaults`` (ebenfalls nur in der Vorschau), „Übernehmen“
    schließt mit Accepted, „Abbrechen“ mit Rejected. Das Hauptfenster wendet
    ``appearance()`` erst nach Accepted an.
    """

    def __init__(
        self,
        appearance: Appearance,
        defaults: Appearance,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dlg_appearance")
        self.setWindowTitle("Darstellung")
        self.setMinimumWidth(460)
        self._defaults = checked_appearance(defaults)
        start = checked_appearance(appearance)
        self._family = start.family
        self._background = start.background
        self._build(start)
        self._update_preview()
        self.cmb_font.currentFontChanged.connect(self._font_changed)
        self.spn_size.valueChanged.connect(self._size_changed)

    def _build(self, appearance: Appearance) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)

        self.cmb_font = QtWidgets.QFontComboBox()
        self.cmb_font.setObjectName("cmb_font")
        self.cmb_font.setCurrentFont(QtGui.QFont(appearance.family))
        self.cmb_font.setMinimumHeight(40)
        self.cmb_font.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.cmb_font.setMinimumContentsLength(12)
        form.addRow("Schriftart:", self.cmb_font)

        self.spn_size = QtWidgets.QSpinBox()
        self.spn_size.setObjectName("spn_size")
        self.spn_size.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
        self.spn_size.setSuffix(" pt")
        self.spn_size.setValue(appearance.size)
        self.spn_size.setMinimumHeight(40)
        form.addRow("Schriftgröße:", self.spn_size)

        self.lbl_background = QtWidgets.QLabel()
        self.lbl_background.setObjectName("lbl_background")
        self.lbl_background.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.lbl_background.setMinimumHeight(40)
        self.grd_background = ButtonGrid("grd_background", 1)
        self.btn_background = make_button("btn_background", "Farbe wählen …")
        self.btn_background.setAutoDefault(False)
        self.btn_background.clicked.connect(self.choose_background)
        self.grd_background.add_button(self.btn_background)
        color_row = QtWidgets.QHBoxLayout()
        color_row.addWidget(self.lbl_background, 1)
        color_row.addWidget(self.grd_background, 1)
        form.addRow("Hintergrundfarbe:", color_row)
        layout.addLayout(form)

        self.lbl_preview_hint = QtWidgets.QLabel(
            "Vorschau – das Programm ändert sich erst mit „Übernehmen“."
        )
        self.lbl_preview_hint.setObjectName("lbl_preview_hint")
        self.lbl_preview_hint.setProperty("role", "hint")
        self.lbl_preview_hint.setWordWrap(True)
        layout.addWidget(self.lbl_preview_hint)
        layout.addWidget(self._build_preview(), 1)

        self.grd_buttons = ButtonGrid("grd_buttons", 3)
        self.btn_reset = make_button(
            "btn_reset", "Zurücksetzen", tooltip="Standarddarstellung in die Vorschau übernehmen"
        )
        self.btn_reset.clicked.connect(self.reset)
        self.btn_cancel = make_button(
            "btn_cancel", "Abbrechen", tooltip="Fenster schließen, nichts ändern"
        )
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_apply = make_button(
            "btn_apply", "Übernehmen", "primary", "Darstellung für das ganze Programm übernehmen"
        )
        self.btn_apply.clicked.connect(self.accept)
        for button, label in (
            (self.btn_reset, f"Zurück{SOFT_HYPHEN}setzen"),
            (self.btn_cancel, f"Ab{SOFT_HYPHEN}brechen"),
            (self.btn_apply, f"Über{SOFT_HYPHEN}nehmen"),
        ):
            button.setAutoDefault(False)
            self.grd_buttons.add_button(button, label)
        self.btn_apply.setDefault(True)
        layout.addWidget(self.grd_buttons)

    def _build_preview(self) -> QtWidgets.QWidget:
        self.frm_preview = QtWidgets.QFrame()
        self.frm_preview.setObjectName("frm_preview")
        preview = QtWidgets.QVBoxLayout(self.frm_preview)
        preview.setContentsMargins(14, 14, 14, 14)
        preview.setSpacing(10)
        self.lbl_preview_display = QtWidgets.QLabel(PREVIEW_DISPLAY)
        self.lbl_preview_display.setObjectName("lbl_preview_display")
        self.lbl_preview_display.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        )
        preview.addWidget(self.lbl_preview_display)
        keys = QtWidgets.QHBoxLayout()
        keys.setSpacing(8)
        self.preview_keys: list[QtWidgets.QPushButton] = []
        for name, text, role in PREVIEW_KEYS:
            key = make_key(name, text, role)
            self.preview_keys.append(key)
            keys.addWidget(key)
        preview.addLayout(keys)
        self.grd_preview_tool = ButtonGrid("grd_preview_tool", 1)
        self.btn_preview_tool = make_button("btn_preview_tool", "Nebenrechnung", "tool")
        self.btn_preview_tool.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.btn_preview_tool.setAutoDefault(False)
        self.grd_preview_tool.add_button(self.btn_preview_tool, f"Neben{SOFT_HYPHEN}rechnung")
        preview.addWidget(self.grd_preview_tool)
        self.lbl_preview = QtWidgets.QLabel(PREVIEW_TEXT)
        self.lbl_preview.setObjectName("lbl_preview")
        self.lbl_preview.setWordWrap(True)
        preview.addWidget(self.lbl_preview, 1)
        return self.frm_preview

    def appearance(self) -> Appearance:
        """Die gewählte Darstellung (gilt erst nach „Übernehmen“ für das Programm)."""
        return Appearance(self._family, self.spn_size.value(), self._background)

    def defaults(self) -> Appearance:
        """Die Standarddarstellung (für „Zurücksetzen“)."""
        return self._defaults

    def set_family(self, family: str) -> None:
        """Schriftart im Dialog setzen, ohne Signale auszulösen."""
        self.cmb_font.blockSignals(True)
        self.cmb_font.setCurrentFont(QtGui.QFont(family))
        self.cmb_font.blockSignals(False)
        self._family = family
        self._update_preview()

    def set_background(self, color: str) -> None:
        """Hintergrundfarbe setzen und die Vorschau aktualisieren."""
        self._background = normalize_color(color)
        self._update_preview()

    def reset(self) -> None:
        """Felder auf die Standarddarstellung setzen; wirkt nur auf die Vorschau."""
        defaults = self._defaults
        self.spn_size.blockSignals(True)
        self.spn_size.setValue(defaults.size)
        self.spn_size.blockSignals(False)
        self._background = defaults.background
        self.set_family(defaults.family)

    def choose_background(self) -> None:
        """Hintergrundfarbe mit dem Farbdialog wählen."""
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

    def _update_preview(self) -> None:
        current = self.appearance()
        text = text_color_for(current.background)
        self.lbl_background.setText(current.background)
        self.lbl_background.setStyleSheet(
            f"QLabel {{ background: {current.background}; color: {text};"
            f" border: 1px solid #808080; border-radius: 8px; }}"
        )
        self.frm_preview.setStyleSheet(preview_stylesheet(current))
