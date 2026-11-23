"""Eingabemodul im Rechnerfenster: fragt die Parameter einer Funktion ab (/F100/-/F160/)."""

import re
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from decimal import Decimal
from functools import partial
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.side_calculator import SideCalculatorDialog
from eingabemodul.widgets import (
    DIALOG_STYLE,
    FIELD_MIN_HEIGHT,
    SOFT_HYPHEN,
    ButtonGrid,
    KeyButton,
    make_button,
    make_key,
    make_label,
    set_state,
    size_keypad,
)
from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
    BranchFunction,
    CalculatorError,
    NumberLike,
    ParameterDef,
    ValidationError,
    format_number,
    to_decimal,
)

SideCallback = Callable[[str, str], None]
SideFrame = Callable[[QtWidgets.QDialog], AbstractContextManager[None]]
NUMBER = re.compile(r"-?(?:[0-9]+(?:,[0-9]*)?|,[0-9]+)(?:E[+-]?[0-9]+)?")
LIST_ENTRY = re.compile(r"[^,;\s]+")
LIST_SEPARATORS = ",; "
LIST_PLACEHOLDER = "z. B. 1, 2, 2, 3"
ENTER_KEYS = (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter)
OWN_KEYS = (
    *ENTER_KEYS,
    QtCore.Qt.Key.Key_Escape,
    QtCore.Qt.Key.Key_Backspace,
    QtCore.Qt.Key.Key_Delete,
)
COMMAND_MODIFIERS = (
    QtCore.Qt.KeyboardModifier.ControlModifier
    | QtCore.Qt.KeyboardModifier.AltModifier
    | QtCore.Qt.KeyboardModifier.MetaModifier
)
CHOICE_BUTTON_LIMIT = 6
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
PANEL_STYLE = (
    DIALOG_STYLE
    + "\nQScrollArea#scr_input, QWidget#wdg_input,"
    " QScrollArea#scr_input > QWidget#qt_scrollarea_viewport"
    " { background: transparent; border: none; }"
    "\nQWidget#grd_actions QPushButton, QWidget#grd_choices QPushButton"
    " { border-radius: 14px; padding: 0px 8px; }"
)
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


def parse_number(text: str) -> Decimal:
    """Liest eine Zahl mit deutschem Dezimalkomma; Punkt gilt ebenfalls als Komma."""
    cleaned = text.strip().replace(".", ",").replace("−", "-").replace("e", "E")
    if not cleaned:
        raise ValidationError("Bitte einen Wert eingeben.")
    if NUMBER.fullmatch(cleaned) is None:
        raise ValidationError(f"„{text.strip()}“ ist keine gültige Zahl.")
    return Decimal(cleaned.replace(",", "."))


def list_entries(text: str) -> list[tuple[int, str]]:
    """Einträge einer Liste wie „1, 2; 3 4“ mit ihrer Position im Text."""
    return [(match.start(), match.group()) for match in LIST_ENTRY.finditer(text)]


def panel_key(name: str, text: str, role: str, tooltip: str = "") -> KeyButton:
    """Taste des Eingabefelds: kleiner als im Nebenrechner, damit alles unter die Anzeige passt."""
    return make_key(name, text, role, tooltip, KEY_HEIGHT, KEY_WIDTH)


def parameter_title(parameter: ParameterDef) -> str:
    """Parametername mit Einheit, z. B. „Zinssatz (%)“."""
    if parameter.unit:
        return f"{parameter.name} ({parameter.unit})"
    return parameter.name


def format_value(parameter: ParameterDef, value: Decimal) -> str:
    """Eingegebener Wert so, wie ihn der Benutzer kennt: Auswahltext oder Zahl mit Einheit."""
    if parameter.choices and 0 <= int(value) < len(parameter.choices):
        return parameter.choices[int(value)]
    unit = f" {parameter.unit}" if parameter.unit else ""
    return f"{format_number(value)}{unit}"


class InputPanel(QtWidgets.QWidget):
    """
    Eingabemodul nach Kap. 7.2 als einbettbares Feld ohne eigenes Fenster.

    ``start`` fragt die Parameter einer Branchenfunktion nacheinander ab: Name mit
    Einheit und Definitionsbereich, Fortschritt, bisherige Eingaben, gesperrte
    Tasten, Fehler direkt im Feld. Am Ende meldet ``finished`` die Werte (bei
    Auswahlen den Index), ``cancelled`` meldet den Abbruch. Danach ist das Feld
    inaktiv, bis ``start`` erneut aufgerufen wird. Nur die Nebenrechnung öffnet
    ein eigenes Fenster (/F150/). Der Inhalt scrollt, wenn die Höhe nicht reicht.

    Die bisherigen Eingaben stehen oben. „Zurück“ oder ein Klick auf einen
    Eintrag springt zu dieser Eingabe zurück (``go_back``); sie und alle
    folgenden stehen dann als Vorschlag im Feld und werden mit „Weiter“ erneut
    bestätigt.

    ``side_frame(dialog)`` darf die Nebenrechnung platzieren und für die Dauer
    des Dialogs etwas um ihn herum tun (das Hauptfenster legt einen grauen
    Filter über sich); ohne ``side_frame`` erscheint sie wie jeder Dialog.

    Die Kurzbeschreibung der Funktion steht im Hauptfenster schon auf ihrer
    Schaltfläche; im Feld erscheint sie nur als Tooltip des Titels, außer
    ``show_description`` ist gesetzt (eigenes Fenster).
    """

    finished = QtCore.pyqtSignal(list)
    cancelled = QtCore.pyqtSignal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.show_description = False
        self.function: BranchFunction | None = None
        self.on_side_calculation: SideCallback | None = None
        self.side_frame: SideFrame | None = None
        self._active = False
        self._values: list[Decimal] = []
        self._entries: list[str] = []
        self._former: list[Decimal] = []
        self._parameter: ParameterDef | None = None
        self.key_size: tuple[int, int] | None = None
        self._restyle_timer = QtCore.QTimer(self)
        self._restyle_timer.setSingleShot(True)
        self._restyle_timer.setInterval(0)
        self._restyle_timer.timeout.connect(self._restyled)
        self._build()
        self.setObjectName("pnl_input")
        self.setStyleSheet(PANEL_STYLE)
        self._set_idle()

    def start(
        self, function: BranchFunction, on_side_calculation: SideCallback | None = None
    ) -> None:
        """
        Beginnt die Abfrage der Parameter von ``function``.

        Eine laufende Eingabe wird dabei ohne Signal verworfen. Jede gültige
        Nebenrechnung meldet ``on_side_calculation(aufgabe, ergebnis)``.
        """
        self.function = function
        self.on_side_calculation = on_side_calculation
        self._values = []
        self._entries = []
        self._former = []
        self._active = True
        self.wdg_input.setEnabled(True)
        self.grd_actions.setEnabled(True)
        self.lbl_title.setText(function.title)
        self.lbl_title.setToolTip(function.description)
        self.lbl_description.setText(function.description)
        self.lbl_description.setVisible(self.show_description and bool(function.description))
        self.btn_done.setVisible(function.repeat_last)
        self._refresh_values()
        self._show_parameter()
        self.scr_input.verticalScrollBar().setValue(0)

    def is_active(self) -> bool:
        """True, solange eine Eingabe läuft (zwischen ``start`` und finished/cancelled)."""
        return self._active

    def values(self) -> list[Decimal]:
        """Die bisher gültig eingegebenen Werte; nach dem Abschluss alle Werte."""
        return list(self._values)

    def current_parameter(self) -> ParameterDef | None:
        """Der gerade abgefragte Parameter, None ohne laufende Eingabe."""
        return self._parameter if self._active else None

    def accepts_numbers(self) -> bool:
        """True, wenn gerade eine Zahl gefragt ist (keine Auswahl)."""
        parameter = self.current_parameter()
        return parameter is not None and not parameter.choices

    def offer_value(self, value: NumberLike) -> bool:
        """
        Setzt einen Wert von außen (z. B. aus der Ergebnisliste) deutsch formatiert ins Feld.

        Passt der Wert nicht zum Parameter (z. B. Kommazahl bei einer Laufzeit),
        erscheint eine Meldung und das Feld bleibt, wie es ist. Sonst steht er im
        Feld (bei einer Liste angehängt) und wird wie ein getippter Wert erst mit
        „Weiter“ übernommen. Bei einer Auswahl oder ohne laufende Eingabe: False.
        """
        parameter = self.current_parameter()
        if parameter is None:
            return False
        if parameter.choices:
            self.show_choice_hint()
            return False
        value = to_decimal(value)
        problem = self.value_problem(value)
        if problem:
            self._show_hint(f"{format_number(value)} lässt sich nicht übernehmen. {problem}")
            return False
        self._put_value(value)
        return True

    def value_problem(self, value: NumberLike) -> str:
        """Warum ``value`` für die aktuelle Eingabe nicht passt; '' wenn er passt."""
        parameter = self.current_parameter()
        if parameter is None:
            return "Es läuft keine Eingabe."
        if parameter.choices:
            return f"„{parameter.name}“ ist eine Auswahl."
        return self._problem(parameter, self._values, to_decimal(value))

    def show_choice_hint(self) -> None:
        """Hinweis, dass bei einer Auswahl kein Zahlenwert übernommen werden kann."""
        parameter = self.current_parameter()
        if parameter is None or not parameter.choices:
            return
        self._show_hint(
            f"„{parameter.name}“ ist eine Auswahl, hier lässt sich keine Zahl übernehmen. "
            "Bitte eine der Möglichkeiten wählen."
        )

    def _build(self) -> None:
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

    def _back_clicked(self) -> None:
        self.go_back()

    def _entry_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        self.go_back(self.lst_values.row(item))

    def _restyled(self) -> None:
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
        """Auswahlliste für Parameter mit vielen Möglichkeiten (z. B. 24 Währungen)."""
        self.frm_select = QtWidgets.QWidget()
        self.frm_select.setObjectName("frm_select")
        row = QtWidgets.QHBoxLayout(self.frm_select)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.cmb_choice = QtWidgets.QComboBox()
        self.cmb_choice.setObjectName("cmb_choice")
        self.cmb_choice.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.cmb_choice.setMinimumHeight(FIELD_MIN_HEIGHT)
        self.cmb_choice.setToolTip("Tippen springt zum passenden Eintrag, Eingabetaste übernimmt")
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
        return self.frm_select

    def _build_actions(self) -> QtWidgets.QWidget:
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

    def _set_idle(self) -> None:
        self._active = False
        self.wdg_input.setEnabled(False)
        self.grd_actions.setEnabled(False)

    def _require_function(self) -> BranchFunction:
        if self.function is None:
            raise RuntimeError("Keine Eingabe gestartet.")
        return self.function

    def _list_mode(self) -> bool:
        """True, wenn der wiederholte letzte Parameter als Liste eingegeben werden darf."""
        function = self.function
        parameter = self.current_parameter()
        return (
            function is not None
            and function.list_input
            and function.repeat_last
            and parameter is not None
            and not parameter.choices
            and len(self._values) >= len(function.parameters) - 1
        )

    def _progress_text(self, index: int, parameter: ParameterDef) -> str:
        function = self._require_function()
        count = len(function.parameters)
        if not function.repeat_last:
            return f"Parameter {index + 1} von {count}"
        if index < count - 1:
            return f"Parameter {index + 1}"
        number = index - count + 2
        return f"{parameter.name} {number} · beliebig viele, abschließen mit „Fertig“"

    def _entry_text(self, index: int, parameter: ParameterDef, value: Decimal) -> str:
        function = self._require_function()
        name = parameter.name
        count = len(function.parameters)
        if function.repeat_last and index >= count - 1:
            name = f"{name} {index - count + 2}"
        return f"{name}: {format_value(parameter, value)}"

    def _show_parameter(self) -> None:
        function = self._require_function()
        index = len(self._values)
        parameter = function.parameter(index, self._values)
        self._parameter = parameter
        listing = self._list_mode()
        former = self._former_value(index, parameter)
        self.lbl_progress.setText(self._progress_text(index, parameter))
        self.lbl_parameter.setText(parameter_title(parameter))
        if parameter.choices and former is not None:
            self.lbl_range.setText(
                f"Bitte eine der Möglichkeiten wählen. Bisher: {parameter.choices[former]}."
            )
        elif parameter.choices:
            self.lbl_range.setText("Bitte eine der Möglichkeiten wählen.")
        elif listing:
            self.lbl_range.setText(
                f"Erlaubt: {parameter.range_text()} · mehrere Werte mit Komma trennen"
            )
        else:
            self.lbl_range.setText(f"Erlaubt: {parameter.range_text()}")
        self.lbl_unit.setText(parameter.unit)
        self.le_value.clear()
        self.le_value.setPlaceholderText(LIST_PLACEHOLDER if listing else "")
        self._hide_error()

        choosing = bool(parameter.choices)
        dropdown = len(parameter.choices) > CHOICE_BUTTON_LIMIT
        self.le_value.setVisible(not choosing)
        self.lbl_unit.setVisible(not choosing and bool(parameter.unit))
        self.frm_keypad.setVisible(not choosing)
        self.grd_choices.setVisible(choosing and not dropdown)
        self.frm_select.setVisible(dropdown)
        self.btn_side.setEnabled(not choosing)
        self.btn_side.setVisible(not choosing)
        self._lock_keys(parameter, listing)
        self._build_choices(() if dropdown else parameter.choices)
        self._fill_select(parameter.choices if dropdown else ())
        self._update_done()
        self.scr_input.verticalScrollBar().setValue(0)
        buttons = self.grd_choices.buttons()
        if dropdown:
            if former is not None:
                self.cmb_choice.setCurrentIndex(former)
            self.cmb_choice.setFocus()
        elif buttons:
            buttons[former or 0].setFocus()
        else:
            self._prefill(index)
            self.le_value.setFocus()

    def _former_value(self, index: int, parameter: ParameterDef) -> int | None:
        """
        Früher gewählte Auswahl für Eingabe ``index`` nach einem Zurückspringen.

        None bei Zahlen, ohne frühere Eingabe oder wenn die Auswahl nicht mehr passt.
        """
        if not parameter.choices or index >= len(self._former):
            return None
        value = self._former[index]
        if value != int(value) or not 0 <= value < len(parameter.choices):
            return None
        return int(value)

    def _prefill(self, index: int) -> None:
        """Nach einem Zurückspringen steht der frühere Wert markiert im Feld (bei Listen alle)."""
        if index >= len(self._former):
            return
        later = self._former[index:] if self._list_mode() else self._former[index : index + 1]
        self.le_value.setText(", ".join(format_number(value) for value in later))
        self.le_value.selectAll()

    def go_back(self, index: int | None = None) -> bool:
        """
        Springt zur Eingabe Nummer ``index`` (ab 0) zurück, ohne Angabe zur letzten.

        Diese und alle späteren Eingaben werden zurückgenommen und als Vorschlag
        vorgemerkt: Beim erneuten Abfragen stehen sie im Feld und werden mit „Weiter“
        bestätigt oder überschrieben. Ein gerade im Feld getippter Wert bleibt
        ebenso vorgemerkt. False, wenn es keine solche Eingabe gibt.
        """
        if not self._active or not self._values:
            return False
        target = len(self._values) - 1 if index is None else index
        if not 0 <= target < len(self._values):
            return False
        later = self._former[len(self._values) :]
        typed = self._typed_values()
        if typed is not None:
            later = typed if self._list_mode() else [*typed, *later[1:]]
        self._former = [*self._values, *later]
        self._values = self._values[:target]
        self._entries = self._entries[:target]
        self._refresh_values()
        self._show_parameter()
        return True

    def _typed_values(self) -> list[Decimal] | None:
        """Gültig lesbare Zahlen im Feld; None bei leerem Feld, Auswahl oder Tippfehler."""
        text = self.le_value.text()
        if not self.accepts_numbers() or not text.strip():
            return None
        texts = [entry for _start, entry in list_entries(text)] if self._list_mode() else [text]
        try:
            return [parse_number(entry) for entry in texts]
        except ValidationError:
            return None

    def _lock_keys(self, parameter: ParameterDef, listing: bool) -> None:
        """Sperrt Tasten, die für diesen Parameter nicht sinnvoll sind (/F120/)."""
        for digit, button in self.digit_keys.items():
            button.setEnabled(digit in parameter.digits)
        self.btn_key_comma.setEnabled(parameter.allows_decimal or listing)
        tip = "Trenner zwischen mehreren Werten" if listing else "Dezimalkomma"
        self.btn_key_comma.setToolTip(tip)
        self.btn_key_comma.setAccessibleName(tip)
        self.btn_key_sign.setEnabled(parameter.allows_negative)

    def _build_choices(self, choices: tuple[str, ...]) -> None:
        self.grd_choices.clear()
        for index, text in enumerate(choices):
            button = make_button(f"btn_choice_{index}", text, "choice")
            button.setAutoDefault(False)
            button.clicked.connect(partial(self.choose, index))
            self.grd_choices.add_button(button)

    def _fill_select(self, choices: tuple[str, ...]) -> None:
        self.cmb_choice.clear()
        self.cmb_choice.addItems(choices)
        self.cmb_choice.setMinimumContentsLength(max((len(text) for text in choices), default=1))
        self.cmb_choice.setCurrentIndex(0 if choices else -1)

    def _refresh_values(self) -> None:
        self.lst_values.clear()
        self.lst_values.addItems(self._entries)
        self.lst_values.scrollToBottom()
        has_entries = bool(self._entries)
        self.frm_values.setVisible(has_entries)
        self.lbl_values_title.setVisible(has_entries)
        self.lst_values.setVisible(has_entries)
        self.btn_back.setEnabled(has_entries)
        self._fit_values_list()

    def _fit_values_list(self) -> None:
        """Höhe der Liste „Bisherige Eingaben“ passend zur Schrift, höchstens VALUE_ROWS Zeilen."""
        self.lst_values.ensurePolished()
        rows = max(1, min(VALUE_ROWS, len(self._entries)))
        row_height = self.lst_values.fontMetrics().height() + 6
        if self.lst_values.count():
            row_height = max(row_height, self.lst_values.sizeHintForRow(0))
        frame = 2 * self.lst_values.frameWidth() + 6
        self.lst_values.setFixedHeight(rows * row_height + frame)

    def _update_done(self) -> None:
        function = self.function
        if function is None or not function.repeat_last:
            return
        typed = 0
        if self.accepts_numbers():
            text = self.le_value.text()
            typed = len(list_entries(text)) if self._list_mode() else int(bool(text.strip()))
        self.btn_done.setEnabled(function.is_complete(len(self._values) + typed))

    def clear_input(self) -> None:
        """Eingabefeld leeren (Taste „C“)."""
        self.le_value.clear()
        self._hide_error()
        self.le_value.setFocus()

    def confirm(self) -> bool:
        """Weiter: Wert oder Liste lesen, prüfen, zum nächsten Parameter (/F130/, /F140/)."""
        parameter = self.current_parameter()
        if parameter is None or parameter.choices:
            return False
        text = self.le_value.text()
        if self._list_mode():
            entries = list_entries(text)
            if len(entries) > 1:
                return self._commit_list(entries)
            text = entries[0][1] if entries else ""
        try:
            value = parse_number(text)
        except ValidationError as error:
            self._show_error(f"{error} Erlaubt: {parameter.range_text()}.")
            return False
        return self._commit(value)

    def choose(self, index: int) -> bool:
        """Auswahl: Index des Eintrags als Wert übernehmen."""
        parameter = self.current_parameter()
        if parameter is None or not parameter.choices:
            return False
        return self._commit(Decimal(index))

    def choose_selected(self) -> bool:
        """„Weiter“ neben der Auswahlliste: den gewählten Eintrag übernehmen."""
        if self.frm_select.isHidden() or self.cmb_choice.currentIndex() < 0:
            return False
        return self.choose(self.cmb_choice.currentIndex())

    def finish(self) -> bool:
        """„Fertig“ bei Funktionen mit beliebig vielen Werten (z. B. Noten)."""
        if not self._active:
            return False
        function = self._require_function()
        if self.le_value.text().strip() and self.accepts_numbers() and not self.confirm():
            return False
        if not self._active:
            return True
        if not function.is_complete(len(self._values)):
            self._show_error("Es fehlen noch Eingaben.")
            return False
        self._complete()
        return True

    def cancel(self) -> None:
        """Abbrechen: nichts berechnen, ``cancelled`` melden (/T80/)."""
        if not self._active:
            return
        self._set_idle()
        self.cancelled.emit()

    def _complete(self) -> None:
        values = list(self._values)
        self._set_idle()
        self.finished.emit(values)

    def _problem(self, parameter: ParameterDef, values: list[Decimal], value: Decimal) -> str:
        """Fehlermeldung, wenn ``value`` nach ``values`` nicht erlaubt ist, sonst ''."""
        try:
            parameter.check(value)
        except CalculatorError as error:
            message = str(error)
            if parameter.range_text() not in message:
                message = f"{message} Erlaubt: {parameter.range_text()}."
            return message
        check = self._require_function().check
        if check is not None:
            try:
                check([*values, value])
            except CalculatorError as error:
                return str(error)
        return ""

    def _commit(self, value: Decimal) -> bool:
        function = self._require_function()
        parameter = self.current_parameter()
        if parameter is None:
            return False
        problem = self._problem(parameter, self._values, value)
        if problem:
            self._show_error(problem)
            return False
        self._add_value(value)
        self._refresh_values()
        if not function.repeat_last and function.is_complete(len(self._values)):
            self._complete()
            return True
        self._show_parameter()
        return True

    def _commit_list(self, entries: list[tuple[int, str]]) -> bool:
        """Alle Einträge einer Liste prüfen und nur übernehmen, wenn jeder gültig ist."""
        function = self._require_function()
        values = list(self._values)
        for number, (start, text) in enumerate(entries, 1):
            parameter = function.parameter(len(values), values)
            try:
                value = parse_number(text)
            except ValidationError:
                self._show_error(
                    f"Eintrag {number} „{text}“ ist keine gültige Zahl. "
                    f"Erlaubt: {parameter.range_text()}.",
                    (start, len(text)),
                )
                return False
            problem = self._problem(parameter, values, value)
            if problem:
                self._show_error(f"Eintrag {number} „{text}“: {problem}", (start, len(text)))
                return False
            values.append(value)
        for value in values[len(self._values) :]:
            self._add_value(value)
        self._refresh_values()
        self._show_parameter()
        return True

    def _add_value(self, value: Decimal) -> None:
        function = self._require_function()
        index = len(self._values)
        parameter = function.parameter(index, self._values)
        self._entries.append(self._entry_text(index, parameter, value))
        self._values.append(value)

    def help_text(self) -> str:
        """Hilfetext zum Berechnungsweg plus aktuellem Definitionsbereich (/F160/)."""
        function = self._require_function()
        parameter = self._parameter
        parts = []
        if function.help_text.strip():
            parts.append(function.help_text.strip())
        if parameter is None:
            return "\n\n".join(parts)
        if parameter.choices:
            allowed = ", ".join(parameter.choices)
            parts.append(f"Aktuelle Eingabe: {parameter_title(parameter)}\nAuswahl: {allowed}")
            return "\n\n".join(parts)
        parts.append(
            f"Aktuelle Eingabe: {parameter_title(parameter)}\n"
            f"Erlaubt: {parameter.range_text()}\n\n"
            "Zahlen mit Komma als Dezimaltrennzeichen eingeben (Punkt geht auch). "
            "Mit „Nebenrechnung“ lässt sich ein Wert vorher mit dem Grundrechner ausrechnen. "
            "„Zurück“ oder ein Klick auf eine bisherige Eingabe ändert diese Eingabe."
        )
        if self._list_mode():
            parts.append(
                "Mehrere Werte lassen sich auf einmal eingeben, getrennt durch Komma, "
                "Semikolon oder Leerzeichen, z. B. „1, 2, 2, 3“. „Weiter“ übernimmt alle, "
                "„Fertig“ rechnet."
            )
        return "\n\n".join(parts)

    def show_help(self) -> None:
        """Hilfetext zur Funktion in einem Hinweisfenster zeigen."""
        if self.function is not None:
            QtWidgets.QMessageBox.information(
                self, f"Hilfe: {self.function.title}", self.help_text()
            )

    def open_side_calculation(self) -> None:
        """Nebenrechnung im eigenen Fenster; Ergebnis übernehmen oder verwerfen (/F150/)."""
        parameter = self.current_parameter()
        if parameter is None or parameter.choices:
            return
        dialog = SideCalculatorDialog(
            self,
            self.on_side_calculation,
            target=parameter_title(parameter),
            validate=self.value_problem,
        )
        if self.key_size is not None:
            dialog.set_key_size(*self.key_size)
        frame = nullcontext() if self.side_frame is None else self.side_frame(dialog)
        try:
            with frame:
                accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            if accepted and dialog.result_value is not None:
                self._put_value(dialog.result_value)
        finally:
            dialog.deleteLater()
        self.le_value.setFocus()

    def _put_value(self, value: NumberLike) -> None:
        """Wert ins Feld schreiben; bei einer Liste als weiteren Eintrag anhängen."""
        text = format_number(value)
        current = self.le_value.text().strip()
        if self._list_mode() and list_entries(current):
            text = f"{current.rstrip(LIST_SEPARATORS)}, {text}"
        self.le_value.setText(text)
        self._hide_error()
        self.le_value.setFocus()

    def _show_error(self, message: str, selection: tuple[int, int] | None = None) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.show()
        if self.accepts_numbers():
            set_state(self.le_value, "error")
            if selection is None:
                self.le_value.selectAll()
            else:
                self.le_value.setSelection(*selection)
            self.le_value.setFocus()

    def _show_hint(self, message: str) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.show()

    def _hide_error(self) -> None:
        self.lbl_error.clear()
        self.lbl_error.hide()
        set_state(self.le_value, "")

    def _blocked(self, what: str) -> None:
        parameter = self.current_parameter()
        allowed = "" if parameter is None else f" Erlaubt: {parameter.range_text()}."
        self._show_hint(f"{what} ist hier nicht möglich.{allowed}")

    def type_text(self, text: str) -> None:
        """Verarbeitet Zeichen so, als kämen sie von der Tastatur (mit allen Sperren)."""
        if self.accepts_numbers():
            for char in text:
                self._type(char)

    def _type(self, char: str) -> None:
        if char in DECIMAL_DIGITS:
            self._digit(char)
        elif char in LIST_SEPARATORS and self._list_mode():
            self._separator()
        elif char in ",.":
            self._comma()
        elif char in "-−±":
            self._toggle_sign()
        elif char == "+":
            self._make_positive()
        elif not char.isspace():
            self._blocked(f"„{char}“")

    def _entry_start(self) -> int:
        """Anfang des Eintrags, in dem der Cursor steht (bei Listen nur der aktuelle Wert)."""
        if not self._list_mode():
            return 0
        before = self.le_value.text()[: self.le_value.cursorPosition()]
        return max(before.rfind(separator) for separator in LIST_SEPARATORS) + 1

    def _digit(self, digit: str) -> None:
        parameter = self.current_parameter()
        if parameter is None or digit not in parameter.digits:
            self._blocked(f"Die Ziffer {digit}")
            return
        field = self.le_value
        start = self._entry_start()
        at_start = not field.hasSelectedText() and field.cursorPosition() == start
        if at_start and field.text()[start:].startswith("-"):
            field.setCursorPosition(start + 1)
        field.insert(digit)

    def _comma_key(self) -> None:
        if self._list_mode():
            self._separator()
        else:
            self._comma()

    def _separator(self) -> None:
        """Trenner zwischen zwei Werten einer Liste; doppelte Trenner entfallen."""
        field = self.le_value
        if field.hasSelectedText():
            field.del_()
        before = field.text()[: field.cursorPosition()].rstrip()
        if not before or before[-1] in LIST_SEPARATORS:
            return
        field.insert(", ")

    def _comma(self) -> None:
        parameter = self.current_parameter()
        if parameter is None or not parameter.allows_decimal:
            self._blocked("Ein Dezimaltrennzeichen" if self._list_mode() else "Ein Komma")
            return
        field = self.le_value
        if field.hasSelectedText():
            field.del_()
        if "," in field.text():
            return
        before = field.text()[: field.cursorPosition()]
        field.insert("0," if before in ("", "-") else ",")

    def _toggle_sign(self) -> None:
        parameter = self.current_parameter()
        if parameter is None or not parameter.allows_negative:
            self._blocked("Ein negatives Vorzeichen")
            return
        field = self.le_value
        start = self._entry_start()
        text = field.text()
        position = field.cursorPosition()
        if text[start:].startswith("-"):
            field.setText(text[:start] + text[start + 1 :])
            field.setCursorPosition(max(start, position - 1))
        else:
            field.setText(text[:start] + "-" + text[start:])
            field.setCursorPosition(position + 1)

    def _make_positive(self) -> None:
        start = self._entry_start()
        if self.le_value.text()[start:].startswith("-"):
            self._toggle_sign()

    def _paste(self) -> None:
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            self.type_text(clipboard.text().strip())

    def _press_enter(self) -> None:
        if self.accepts_numbers():
            self.confirm()
        elif not self.frm_select.isHidden():
            self.choose_selected()
        else:
            focus = QtWidgets.QApplication.focusWidget()
            if focus in self.grd_choices.buttons() and isinstance(focus, QtWidgets.QPushButton):
                focus.click()

    def _handle_key(self, event: QtGui.QKeyEvent) -> bool:
        if event.key() in ENTER_KEYS:
            self.confirm()
            return True
        if event.matches(QtGui.QKeySequence.StandardKey.Paste):
            self._paste()
            return True
        text = event.text()
        if not text or not text.isprintable():
            return False
        self.type_text(text)
        return True

    @override
    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if (
            watched is self.le_value
            and event.type() == QtCore.QEvent.Type.KeyPress
            and isinstance(event, QtGui.QKeyEvent)
            and self._active
        ):
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self.cancel()
                return True
            if self._handle_key(event):
                return True
        return bool(super().eventFilter(watched, event))

    def _own_key(self, event: QtGui.QKeyEvent) -> bool:
        """Tasten, die das Feld selbst braucht und die keine Tastenkürzel auslösen sollen."""
        if event.modifiers() & COMMAND_MODIFIERS:
            return False
        text = event.text()
        return event.key() in OWN_KEYS or (bool(text) and text.isprintable())

    @override
    def event(self, event: QtCore.QEvent) -> bool:
        if (
            event.type() == QtCore.QEvent.Type.ShortcutOverride
            and isinstance(event, QtGui.QKeyEvent)
            and self._active
            and self._own_key(event)
        ):
            event.accept()
            return True
        return bool(super().event(event))

    def handle_key(self, event: QtGui.QKeyEvent) -> bool:
        """
        Verarbeitet eine Taste, die nicht im Eingabefeld gedrückt wurde (z. B. im Hauptfenster).

        Esc bricht ab, die Eingabetaste bestätigt, Ziffern und Rücktaste gehen ins
        Feld. True, wenn die Taste verarbeitet wurde.
        """
        if not self._active or event.modifiers() & COMMAND_MODIFIERS:
            return False
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.cancel()
            return True
        if event.key() in ENTER_KEYS:
            self._press_enter()
            return True
        text = event.text()
        if self.accepts_numbers():
            if event.key() == QtCore.Qt.Key.Key_Backspace:
                self.le_value.setFocus()
                self.le_value.backspace()
                return True
            if text and text.isprintable():
                self.le_value.setFocus()
                self.type_text(text)
                return True
        return False

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if not self.handle_key(event):
            super().keyPressEvent(event)

    @override
    def changeEvent(self, event: QtCore.QEvent) -> None:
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
        super().resizeEvent(event)
        self._place_actions()
