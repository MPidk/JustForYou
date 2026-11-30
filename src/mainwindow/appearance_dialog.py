"""Darstellungsdialog: Schriftart, Schriftgröße und Farbschema (Kap. 7.2)."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets, uic

from auslieferung.schemes import (
    DARK,
    DEFAULT_SCHEME,
    SCHEMES,
    ColorScheme,
    key_colors,
    scheme_or_default,
    text_color_for,
)
from eingabemodul.widgets import SOFT_HYPHEN, ButtonGrid, make_button, make_key

MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 32
BASE_FONT_SIZE = 10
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
SWATCH_PIXELS = 20
SWATCH_FRAME = "#808080"
UI_FILE = Path(__file__).resolve().parent / "ui" / "appearance_dialog.ui"


@dataclass(frozen=True)
class Appearance:
    """Darstellung aller Fenster: Schriftfamilie, Schriftgröße in pt, Schlüssel des Farbschemas."""

    family: str
    size: int
    scheme: str = DEFAULT_SCHEME


def clamp_font_size(size: int) -> int:
    """Schriftgröße auf den erlaubten Bereich begrenzen."""
    return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size)))


def checked_appearance(
    appearance: Appearance, schemes: Sequence[ColorScheme] = SCHEMES
) -> Appearance:
    """
    Darstellung mit gültiger Größe und freigegebenem Farbschema.

    Eine leere Schriftart wird die aktuelle Schrift; ein nicht freigegebenes
    Schema wird das Standardschema bzw. das erste freigegebene
    (``scheme_or_default``).
    """
    family = appearance.family.strip() or QtWidgets.QApplication.font().family()
    scheme = scheme_or_default(appearance.scheme, schemes).key
    return Appearance(family, clamp_font_size(appearance.size), scheme)


def _pixels(base: int, size: int) -> int:
    """Pixelgröße wie im Stylesheet des Hauptfensters: wächst mit der Schriftgröße mit."""
    return max(1, round(base * clamp_font_size(size) / BASE_FONT_SIZE))


def _family(family: str) -> str:
    """Schriftname ohne Zeichen, die das Stylesheet stören; sonst „sans-serif“."""
    return family.replace('"', "").replace("\\", "").replace(";", "").strip() or "sans-serif"


def preview_stylesheet(appearance: Appearance, scheme: ColorScheme, theme: str = DARK) -> str:
    """
    Stylesheet nur für den Vorschaubereich des Dialogs.

    Hintergrund und Akzent des Farbschemas (für ``theme``), Schriftart und
    Schriftgröße wirken hier so, wie sie nach „Übernehmen“ im Programm wirken;
    Größen in px wachsen im selben Verhältnis mit wie im Hauptfenster
    (10 pt = 100 %).
    """
    background = scheme.background(theme)
    text = text_color_for(background)
    accent = key_colors(scheme.accent(theme))
    family = _family(appearance.family)
    display_family = DISPLAY_FONT if DISPLAY_FONT in QtGui.QFontDatabase.families() else family
    size = clamp_font_size(appearance.size)
    return (
        f"QFrame#frm_preview {{ background: {background}; border: 1px solid #808080;"
        " border-radius: 12px; }\n"
        f'QFrame#frm_preview QLabel {{ font-family: "{family}"; font-size: {size}pt;'
        f" color: {text}; background: transparent; border: none; }}\n"
        f'QFrame#frm_preview QLabel#lbl_preview_display {{ font-family: "{display_family}";'
        f" font-size: {_pixels(DISPLAY_PIXELS, size)}px; color: {accent.base};"
        " background: #000000; border: 3px solid #000000; border-bottom-color: #3D3D3D;"
        " border-radius: 12px; padding: 6px 12px; }\n"
        f'QFrame#frm_preview QPushButton {{ font-family: "{family}";'
        f" font-size: {_pixels(KEY_PIXELS, size)}px; font-weight: 500; color: #FFFFFF;"
        " background: #333333; border: 2px solid #0A0A0A; border-radius: 12px;"
        " padding: 0px 6px; }\n"
        f'QFrame#frm_preview QPushButton[role="op"] {{ color: {accent.label};'
        f" background: {accent.base}; }}\n"
        "QFrame#frm_preview QPushButton#btn_preview_tool"
        f" {{ font-size: {_pixels(BUTTON_PIXELS, size)}px; color: {accent.base};"
        " font-weight: 600; }"
    )


def scheme_icon(scheme: ColorScheme, theme: str) -> QtGui.QIcon:
    """Farbfeld für die Auswahlliste: Fensterhintergrund mit Punkt in der Akzentfarbe."""
    pixmap = QtGui.QPixmap(SWATCH_PIXELS, SWATCH_PIXELS)
    pixmap.fill(QtGui.QColor(scheme.background(theme)))
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtGui.QColor(SWATCH_FRAME))
    painter.drawRect(0, 0, SWATCH_PIXELS - 1, SWATCH_PIXELS - 1)
    painter.setBrush(QtGui.QColor(scheme.accent(theme)))
    painter.drawEllipse(4, 4, SWATCH_PIXELS - 8, SWATCH_PIXELS - 8)
    painter.end()
    return QtGui.QIcon(pixmap)


class AppearanceDialog(QtWidgets.QDialog):
    """
    Dialog für Schriftart, Schriftgröße (10–32 pt) und Farbschema.

    Zur Wahl stehen nur die freigegebenen Farbschemata ``schemes`` (bei der
    Auslieferung höchstens vier); ``theme`` (Hell/Dunkel) bestimmt, welche
    Hälfte der Schemata Auswahlliste und Vorschau zeigen. Jede Auswahl ändert
    nur den Vorschaubereich im Dialog. „Zurücksetzen“ setzt die Felder auf
    ``defaults`` (ebenfalls nur in der Vorschau), „Übernehmen“ schließt mit
    Accepted, „Abbrechen“ mit Rejected. Das Hauptfenster wendet
    ``appearance()`` erst nach Accepted an.
    """

    lay_dialog: QtWidgets.QVBoxLayout
    cmb_font: QtWidgets.QFontComboBox
    spn_size: QtWidgets.QSpinBox
    cmb_scheme: QtWidgets.QComboBox
    frm_preview: QtWidgets.QFrame
    lay_preview: QtWidgets.QVBoxLayout
    lbl_preview: QtWidgets.QLabel
    lbl_preview_display: QtWidgets.QLabel
    lay_preview_keys: QtWidgets.QHBoxLayout

    def __init__(
        self,
        appearance: Appearance,
        defaults: Appearance,
        parent: QtWidgets.QWidget | None = None,
        *,
        schemes: Sequence[ColorScheme] = SCHEMES,
        theme: str = DARK,
    ) -> None:
        """Dialog mit der aktuellen Darstellung und Vorschau aufbauen."""
        super().__init__(parent)
        self._schemes = tuple(schemes)
        self._theme = theme
        self._defaults = checked_appearance(defaults, self._schemes)
        start = checked_appearance(appearance, self._schemes)
        self._family = start.family
        self._build(start)
        self._update_preview()
        self.cmb_font.currentFontChanged.connect(self._font_changed)
        self.spn_size.valueChanged.connect(self._update_preview)
        self.cmb_scheme.currentIndexChanged.connect(self._update_preview)

    def _build(self, appearance: Appearance) -> None:
        """
        Aufbau aus ``ui/appearance_dialog.ui``.

        Die Einträge der Schema-Auswahl, die Vorschautasten und die
        Schaltflächen-Raster (``ButtonGrid``) entstehen hier im Code und kommen
        in die dafür vorgesehenen Widgets und Layouts der .ui-Datei.
        """
        uic.loadUi(str(UI_FILE), self)
        self.cmb_font.setCurrentFont(QtGui.QFont(appearance.family))
        self.spn_size.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
        self.spn_size.setValue(appearance.size)
        self.cmb_scheme.setIconSize(QtCore.QSize(SWATCH_PIXELS, SWATCH_PIXELS))
        for scheme in self._schemes:
            self.cmb_scheme.addItem(scheme_icon(scheme, self._theme), scheme.title, scheme.key)
        self.cmb_scheme.setCurrentIndex(self.cmb_scheme.findData(appearance.scheme))
        self._build_preview()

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
        self.lay_dialog.addWidget(self.grd_buttons)

    def _build_preview(self) -> None:
        """Vorschau: Anzeige, Tasten und Schaltfläche wie im Programm, darunter Beispieltext."""
        self.lbl_preview_display.setText(PREVIEW_DISPLAY)
        self.lbl_preview.setText(PREVIEW_TEXT)
        self.preview_keys: list[QtWidgets.QPushButton] = []
        for name, text, role in PREVIEW_KEYS:
            key = make_key(name, text, role)
            self.preview_keys.append(key)
            self.lay_preview_keys.addWidget(key)
        self.grd_preview_tool = ButtonGrid("grd_preview_tool", 1)
        self.btn_preview_tool = make_button("btn_preview_tool", "Nebenrechnung", "tool")
        self.btn_preview_tool.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.btn_preview_tool.setAutoDefault(False)
        self.grd_preview_tool.add_button(self.btn_preview_tool, f"Neben{SOFT_HYPHEN}rechnung")
        self.lay_preview.insertWidget(2, self.grd_preview_tool)
        self.lay_preview.setStretchFactor(self.lbl_preview, 1)

    def appearance(self) -> Appearance:
        """Die gewählte Darstellung (gilt erst nach „Übernehmen“ für das Programm)."""
        return Appearance(self._family, self.spn_size.value(), self.scheme().key)

    def scheme(self) -> ColorScheme:
        """Das gewählte Farbschema."""
        return self._schemes[max(0, self.cmb_scheme.currentIndex())]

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

    def set_scheme(self, key: str) -> None:
        """Freigegebenes Farbschema auswählen; die Vorschau folgt über das Signal."""
        index = self.cmb_scheme.findData(key)
        if index < 0:
            raise ValueError(f"Farbschema {key!r} ist nicht freigegeben.")
        self.cmb_scheme.setCurrentIndex(index)

    def reset(self) -> None:
        """Felder auf die Standarddarstellung setzen; wirkt nur auf die Vorschau."""
        defaults = self._defaults
        for widget in (self.spn_size, self.cmb_scheme):
            widget.blockSignals(True)
        self.spn_size.setValue(defaults.size)
        self.cmb_scheme.setCurrentIndex(self.cmb_scheme.findData(defaults.scheme))
        for widget in (self.spn_size, self.cmb_scheme):
            widget.blockSignals(False)
        self.set_family(defaults.family)

    def _font_changed(self, font: QtGui.QFont) -> None:
        """Neue Schriftart merken und die Vorschau aktualisieren."""
        self._family = font.family()
        self._update_preview()

    def _update_preview(self) -> None:
        """Vorschau mit der gewählten Darstellung neu einfärben."""
        self.frm_preview.setStyleSheet(
            preview_stylesheet(self.appearance(), self.scheme(), self._theme)
        )
