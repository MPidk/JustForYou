"""Aufbau und Größe des Eingabefelds: Tastenfeld, Auswahl, Schaltflächen, Platz."""

from functools import partial
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.input_base import PanelBase
from eingabemodul.widgets import (
    FIELD_MIN_HEIGHT,
    SOFT_HYPHEN,
    ButtonGrid,
    KeyButton,
    make_button,
    make_key,
    make_label,
    size_keypad,
)
from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
)

CHOICE_COLUMNS = 3
ACTION_COLUMNS = 5
VALUES_TITLE = "Bisherige Eingaben · zum Ändern anklicken"
VALUES_TIP = "Eintrag anklicken, um diese Eingabe zu ändern"
ACTION_SHARE = 1 / 3
VALUE_ROWS = 4
CONTENT_MARGIN = 8
CONTENT_SPACING = 6
KEY_HEIGHT = 44
KEY_WIDTH = 40
KEYPAD = (
    (
        ("btn_key_7", "7", "digit", ""),
        ("btn_key_8", "8", "digit", ""),
        ("btn_key_9", "9", "digit", ""),
        ("btn_key_backspace", "⌫", "func", "Rücktaste: letztes Zeichen löschen"),
    ),
    (
        ("btn_key_4", "4", "digit", ""),
        ("btn_key_5", "5", "digit", ""),
        ("btn_key_6", "6", "digit", ""),
        ("btn_key_clear", "C", "func", "Löschen: Eingabefeld leeren"),
    ),
    (
        ("btn_key_1", "1", "digit", ""),
        ("btn_key_2", "2", "digit", ""),
        ("btn_key_3", "3", "digit", ""),
        ("btn_key_sign", "±", "func", "Vorzeichen wechseln"),
    ),
)


def panel_key(name: str, text: str, role: str, tooltip: str = "") -> KeyButton:
    """Taste des Eingabefelds: kleiner als im Nebenrechner, damit alles unter die Anzeige passt."""
    return make_key(name, text, role, tooltip, KEY_HEIGHT, KEY_WIDTH)


class InputLayoutMixin(PanelBase):
    """Aufbau und Größe des Eingabefelds: Tastenfeld, Auswahl, Schaltflächen, Platz."""

    def _build(self) -> None:
        """Eingabebereich mit Bildlauf, Feldern, Tastenfeld und Aktionstasten aufbauen."""
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scr_input = QtWidgets.QScrollArea()
        self.scr_input.setObjectName("scr_input")
        self.scr_input.setWidgetResizable(True)
        self.scr_input.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scr_input.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.wdg_input = QtWidgets.QWidget()
        self.wdg_input.setObjectName("wdg_input")
        layout = QtWidgets.QVBoxLayout(self.wdg_input)
        layout.setContentsMargins(CONTENT_MARGIN, CONTENT_MARGIN, CONTENT_MARGIN, CONTENT_MARGIN)
        layout.setSpacing(CONTENT_SPACING)
        self.lay_content = layout

        self.lbl_title = make_label("lbl_title", role="heading")
        layout.addWidget(self.lbl_title)
        self.lbl_description = make_label("lbl_description", role="hint")
        layout.addWidget(self.lbl_description)
        layout.addWidget(self._build_values())
        self.lbl_progress = make_label("lbl_progress", role="section")
        layout.addWidget(self.lbl_progress)

        self.lbl_parameter = make_label("lbl_parameter")
        font = self.lbl_parameter.font()
        font.setBold(True)
        self.lbl_parameter.setFont(font)
        layout.addWidget(self.lbl_parameter)
        self.lbl_range = make_label("lbl_range", role="hint")
        layout.addWidget(self.lbl_range)

        row = QtWidgets.QHBoxLayout()
        self.le_value = QtWidgets.QLineEdit()
        self.le_value.setObjectName("le_value")
        self.le_value.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.le_value.setMinimumHeight(FIELD_MIN_HEIGHT)
        self.le_value.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
        self.le_value.setAcceptDrops(False)
        self.le_value.installEventFilter(self)
        self.le_value.textChanged.connect(self._update_done)
        self.lbl_parameter.setBuddy(self.le_value)
        self.lbl_unit = make_label("lbl_unit")
        self.lbl_unit.setWordWrap(False)
        row.addWidget(self.le_value, 1)
        row.addWidget(self.lbl_unit)
        layout.addLayout(row)

        self.lbl_error = make_label("lbl_error")
        self.lbl_error.setProperty("state", "error")
        self.lbl_error.hide()
        layout.addWidget(self.lbl_error)

        layout.addWidget(self._build_keypad(), 1)
        self.grd_choices = ButtonGrid("grd_choices", CHOICE_COLUMNS)
        self.frm_choices = self.grd_choices
        layout.addWidget(self.grd_choices)
        layout.addWidget(self._build_select())
        layout.addStretch(0)

        self.scr_input.setWidget(self.wdg_input)
        self.wdg_input.setAutoFillBackground(False)
        self.scr_input.viewport().setAutoFillBackground(False)
        outer.addWidget(self.scr_input, 1)
        self.lay_pinned = QtWidgets.QVBoxLayout()
        self.lay_pinned.setContentsMargins(CONTENT_MARGIN, 0, CONTENT_MARGIN, CONTENT_MARGIN)
        self.lay_pinned.addWidget(self._build_actions())
        self._actions_pinned = True
        outer.addLayout(self.lay_pinned)

    def _build_values(self) -> QtWidgets.QWidget:
        """Bisherige Eingaben über dem aktuellen Parameter; ein Klick springt zurück."""
        self.frm_values = QtWidgets.QWidget()
        self.frm_values.setObjectName("frm_values")
        column = QtWidgets.QVBoxLayout(self.frm_values)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(CONTENT_SPACING)
        self.lbl_values_title = make_label("lbl_values_title", VALUES_TITLE, "hint")
        column.addWidget(self.lbl_values_title)
        self.lst_values = QtWidgets.QListWidget()
        self.lst_values.setObjectName("lst_values")
        self.lst_values.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed
        )
        self.lst_values.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.lst_values.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.lst_values.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.lst_values.setWordWrap(True)
        self.lst_values.setToolTip(VALUES_TIP)
        self.lst_values.viewport().setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.lst_values.itemClicked.connect(self._entry_clicked)
        column.addWidget(self.lst_values)
        return self.frm_values

    def _restyled(self) -> None:
        """Nach Schrift- oder Stiländerung Werteliste und Aktionstasten einpassen."""
        self._fit_values_list()
        self._place_actions()

    def actions_pinned(self) -> bool:
        """True, wenn die Schaltflächen fest unter dem scrollbaren Inhalt stehen."""
        return self._actions_pinned

    def set_key_size(self, key: int, gap: int) -> None:
        """Tasten so groß wie im Grundrechner (``key`` Pixel, ``gap`` Abstand)."""
        self.key_size = (key, gap)
        size_keypad(self.frm_keypad.layout(), key, gap)

    def keypad_overhead(self) -> int:
        """Breite, die das Feld neben seinem Tastenfeld braucht (Ränder und Scrollleiste)."""
        bar = self.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ScrollBarExtent)
        return 2 * CONTENT_MARGIN + bar

    def minimum_width(self) -> int:
        """Schmalste Breite, in der nichts abgeschnitten wird (Inhalt plus Scrollleiste)."""
        bar = self.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ScrollBarExtent)
        content = self.wdg_input.minimumSizeHint().width()
        actions = self.grd_actions.minimumSizeHint().width() + 2 * CONTENT_MARGIN
        return max(content, actions) + bar

    def _place_actions(self) -> None:
        """
        Schaltflächen fest unten, solange sie höchstens ``ACTION_SHARE`` der Höhe brauchen.

        Bei großer Schrift in einem niedrigen Fenster wandern sie ans Ende des
        scrollbaren Inhalts, damit für Parameter und Tastatur genug Platz bleibt.
        """
        height = self.height()
        if height <= 0:
            return
        needed = self.grd_actions.heightForWidth(max(1, self.width() - 2 * CONTENT_MARGIN))
        pinned = needed <= height * ACTION_SHARE
        if pinned == self._actions_pinned:
            return
        self._actions_pinned = pinned
        if pinned:
            self.lay_content.removeWidget(self.grd_actions)
            self.lay_pinned.addWidget(self.grd_actions)
        else:
            self.lay_pinned.removeWidget(self.grd_actions)
            self.lay_content.insertWidget(self.lay_content.count() - 1, self.grd_actions)
        self.grd_actions.show()
        self.updateGeometry()

    def _build_keypad(self) -> QtWidgets.QWidget:
        """Tastenfeld mit Ziffern, Komma und Vorzeichen aufbauen und verbinden."""
        self.frm_keypad = QtWidgets.QWidget()
        self.frm_keypad.setObjectName("frm_keypad")
        grid = QtWidgets.QGridLayout(self.frm_keypad)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(CONTENT_SPACING)
        keys: dict[str, QtWidgets.QPushButton] = {}
        for row, line in enumerate(KEYPAD):
            for column, (name, text, role, tooltip) in enumerate(line):
                keys[name] = panel_key(name, text, role, tooltip)
                grid.addWidget(keys[name], row, column)
        keys["btn_key_0"] = panel_key("btn_key_0", "0", "digit")
        grid.addWidget(keys["btn_key_0"], 3, 0, 1, 2)

        self.digit_keys = {digit: keys[f"btn_key_{digit}"] for digit in DECIMAL_DIGITS}
        for digit, button in self.digit_keys.items():
            button.clicked.connect(partial(self._type, digit))
        self.btn_key_sign = keys["btn_key_sign"]
        self.btn_key_sign.clicked.connect(self._toggle_sign)
        self.btn_key_clear = keys["btn_key_clear"]
        self.btn_key_clear.clicked.connect(self.clear_input)
        self.btn_key_backspace = keys["btn_key_backspace"]
        self.btn_key_backspace.clicked.connect(self.le_value.backspace)
        self.btn_key_comma = panel_key("btn_key_comma", ",", "digit", "Dezimalkomma")
        self.btn_key_comma.clicked.connect(self._comma_key)
        grid.addWidget(self.btn_key_comma, 3, 2)
        self.btn_ok = panel_key("btn_ok", "Weiter", "primary", "Wert bestätigen und weiter")
        self.btn_ok.clicked.connect(self.confirm)
        grid.addWidget(self.btn_ok, 3, 3)
        return self.frm_keypad

    def _build_select(self) -> QtWidgets.QWidget:
        """Auswahlliste zum Tippen für viele Möglichkeiten (30 Währungen, Aktiensuche)."""
        self.frm_select = QtWidgets.QWidget()
        self.frm_select.setObjectName("frm_select")
        column = QtWidgets.QVBoxLayout(self.frm_select)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(CONTENT_SPACING)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.cmb_choice = QtWidgets.QComboBox()
        self.cmb_choice.setObjectName("cmb_choice")
        self.cmb_choice.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.cmb_choice.setMinimumHeight(FIELD_MIN_HEIGHT)
        self.cmb_choice.setToolTip(
            "Tippen filtert bzw. sucht, Pfeiltasten oder Klick wählen, Eingabetaste übernimmt"
        )
        expanding = QtWidgets.QSizePolicy.Policy.Expanding
        self.cmb_choice.setSizePolicy(expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.btn_choice_ok = make_key(
            "btn_choice_ok", "Weiter", "primary", "Auswahl übernehmen und weiter"
        )
        self.btn_choice_ok.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Preferred
        )
        self.btn_choice_ok.clicked.connect(self.choose_selected)
        row.addWidget(self.cmb_choice, 1)
        row.addWidget(self.btn_choice_ok)
        column.addLayout(row)
        self.lbl_search = make_label("lbl_search", role="hint")
        self.lbl_search.hide()
        column.addWidget(self.lbl_search)
        return self.frm_select

    def _build_actions(self) -> QtWidgets.QWidget:
        """Aktionstasten Zurück, Nebenrechnung, Hilfe und Fertig anlegen."""
        self.grd_actions = ButtonGrid("grd_actions", ACTION_COLUMNS)
        self.btn_back = make_button(
            "btn_back", "Zurück", "tool", "Zur vorherigen Eingabe zurückgehen und sie ändern"
        )
        self.btn_back.clicked.connect(self._back_clicked)
        self.btn_side = make_button(
            "btn_side", "Nebenrechnung", "tool", "Wert mit dem Grundrechner ausrechnen"
        )
        self.btn_side.clicked.connect(self.open_side_calculation)
        self.btn_help = make_button(
            "btn_help", "Hilfe", "tool", "Berechnungsweg und erlaubte Werte anzeigen"
        )
        self.btn_help.clicked.connect(self.show_help)
        self.btn_done = make_button(
            "btn_done", "Fertig", "primary", "Eingabe beenden und mit den Werten rechnen"
        )
        self.btn_done.clicked.connect(self.finish)
        self.btn_cancel = make_button(
            "btn_cancel", "Abbrechen", tooltip="Eingabe abbrechen, nichts berechnen"
        )
        self.btn_cancel.clicked.connect(self.cancel)
        for button, label in (
            (self.btn_back, "Zurück"),
            (self.btn_side, f"Neben{SOFT_HYPHEN}rechnung"),
            (self.btn_help, "Hilfe"),
            (self.btn_done, "Fertig"),
            (self.btn_cancel, f"Ab{SOFT_HYPHEN}brechen"),
        ):
            button.setAutoDefault(False)
            self.grd_actions.add_button(button, label)
        return self.grd_actions

    def _fit_values_list(self) -> None:
        """Höhe der Liste „Bisherige Eingaben“ passend zur Schrift, höchstens VALUE_ROWS Zeilen."""
        self.lst_values.ensurePolished()
        rows = max(1, min(VALUE_ROWS, len(self._entries)))
        row_height = self.lst_values.fontMetrics().height() + 6
        if self.lst_values.count():
            row_height = max(row_height, self.lst_values.sizeHintForRow(0))
        frame = 2 * self.lst_values.frameWidth() + 6
        self.lst_values.setFixedHeight(rows * row_height + frame)

    @override
    def changeEvent(self, event: QtCore.QEvent) -> None:
        """Bei Schrift- oder Stiländerung das Neueinpassen anstoßen."""
        if event.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            self._restyle_timer.start()
        super().changeEvent(event)

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Größe ohne Scrollen: Inhalt plus die Schaltflächen darunter in der aktuellen Breite."""
        bar = self.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ScrollBarExtent)
        content = self.wdg_input.sizeHint()
        width = max(self.width(), content.width() + bar)
        layout = self.wdg_input.layout()
        content_height = content.height()
        if layout is not None and layout.hasHeightForWidth():
            content_height = layout.totalHeightForWidth(max(1, width - bar))
        if self._actions_pinned:
            actions = self.grd_actions.heightForWidth(max(1, width - 2 * CONTENT_MARGIN))
            content_height += actions + CONTENT_MARGIN
        return QtCore.QSize(content.width() + bar, content_height)

    @override
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Aktionstasten nach einer Größenänderung neu anordnen."""
        super().resizeEvent(event)
        self._place_actions()
