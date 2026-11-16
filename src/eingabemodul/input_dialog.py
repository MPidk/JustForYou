"""Eingabemodul: fragt die Parameter einer Branchenfunktion ab (/F100/-/F160/)."""

import re
from collections.abc import Callable, Sequence
from functools import partial
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.side_calculator import SideCalculatorDialog
from eingabemodul.widgets import (
    DIALOG_STYLE,
    FIELD_MIN_HEIGHT,
    make_button,
    make_key,
    make_label,
    set_state,
)
from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
    BranchFunction,
    CalculatorError,
    FunctionResult,
    ParameterDef,
    ValidationError,
    format_number,
)

SideCallback = Callable[[str, str], None]
NUMBER = re.compile(r"-?(?:[0-9]+(?:,[0-9]*)?|,[0-9]+)(?:E[+-]?[0-9]+)?")
ENTER_KEYS = (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter)
CHOICE_COLUMNS = 3
MAX_CHOICE_ROWS = 6
VALUE_ROWS = 4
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


def parse_number(text: str) -> float:
    """Liest eine Zahl mit deutschem Dezimalkomma; Punkt gilt ebenfalls als Komma."""
    cleaned = text.strip().replace(".", ",").replace("−", "-").replace("e", "E")
    if not cleaned:
        raise ValidationError("Bitte einen Wert eingeben.")
    if NUMBER.fullmatch(cleaned) is None:
        raise ValidationError(f"„{text.strip()}“ ist keine gültige Zahl.")
    return float(cleaned.replace(",", "."))


def parameter_title(parameter: ParameterDef) -> str:
    """Parametername mit Einheit, z. B. „Zinssatz (%)“."""
    if parameter.unit:
        return f"{parameter.name} ({parameter.unit})"
    return parameter.name


def format_value(parameter: ParameterDef, value: float) -> str:
    """Eingegebener Wert so, wie ihn der Benutzer kennt: Auswahltext oder Zahl mit Einheit."""
    if parameter.choices and 0 <= int(value) < len(parameter.choices):
        return parameter.choices[int(value)]
    unit = f" {parameter.unit}" if parameter.unit else ""
    return f"{format_number(value)}{unit}"


class InputDialog(QtWidgets.QDialog):
    """
    Eingabemodul nach Kap. 7.2 des Pflichtenhefts.

    Zeigt den branchenrichtigen Parameternamen mit Einheit und Definitionsbereich,
    den Fortschritt und die bisherigen Eingaben. Unzulässige Tasten sind gesperrt,
    ungültige Werte werden mit Wertebereich gemeldet und neu abgefragt.
    """

    def __init__(
        self,
        function: BranchFunction,
        parent: QtWidgets.QWidget | None = None,
        on_side_calculation: SideCallback | None = None,
    ) -> None:
        super().__init__(parent)
        self.function = function
        self.on_side_calculation = on_side_calculation
        self._values: list[float] = []
        self._entries: list[str] = []
        self._parameter = function.parameter(0, [])
        self._choice_buttons: list[QtWidgets.QPushButton] = []
        self.setObjectName("dlg_input")
        self.setWindowTitle(function.title)
        self.setStyleSheet(DIALOG_STYLE)
        self.setMinimumWidth(420)
        self._build()
        self._refresh_values()
        self._show_parameter()

    def values(self) -> list[float]:
        """Die bisher gültig eingegebenen Werte, nach „OK“ beim letzten Parameter alle."""
        return list(self._values)

    def current_parameter(self) -> ParameterDef:
        return self._parameter

    def _build(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        self.lbl_description = make_label("lbl_description", self.function.description, "hint")
        self.lbl_description.setVisible(bool(self.function.description))
        layout.addWidget(self.lbl_description)
        self.lbl_progress = make_label("lbl_progress", role="section")
        layout.addWidget(self.lbl_progress)

        self.lbl_values_title = make_label("lbl_values_title", "Bisherige Eingaben", "hint")
        layout.addWidget(self.lbl_values_title)
        self.lst_values = QtWidgets.QListWidget()
        self.lst_values.setObjectName("lst_values")
        self.lst_values.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.lst_values.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.lst_values)

        self.lbl_parameter = make_label("lbl_parameter")
        font = self.lbl_parameter.font()
        font.setBold(True)
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * 1.3)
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
        self.frm_choices = QtWidgets.QWidget()
        self.frm_choices.setObjectName("frm_choices")
        self.lay_choices = QtWidgets.QGridLayout(self.frm_choices)
        self.lay_choices.setContentsMargins(0, 0, 0, 0)
        self.lay_choices.setSpacing(8)
        layout.addWidget(self.frm_choices, 1)

        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(10)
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
        self.btn_done.setVisible(self.function.repeat_last)
        self.btn_cancel = make_button(
            "btn_cancel", "Abbrechen", tooltip="Eingabe abbrechen, nichts berechnen"
        )
        self.btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_side)
        buttons.addWidget(self.btn_help)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_done)
        buttons.addWidget(self.btn_cancel)
        layout.addLayout(buttons)

    def _build_keypad(self) -> QtWidgets.QWidget:
        self.frm_keypad = QtWidgets.QWidget()
        self.frm_keypad.setObjectName("frm_keypad")
        grid = QtWidgets.QGridLayout(self.frm_keypad)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        keys: dict[str, QtWidgets.QPushButton] = {}
        for row, line in enumerate(KEYPAD):
            for column, (name, text, role, tooltip) in enumerate(line):
                keys[name] = make_key(name, text, role, tooltip)
                grid.addWidget(keys[name], row, column)
        keys["btn_key_0"] = make_key("btn_key_0", "0", "digit")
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
        self.btn_key_comma = make_key("btn_key_comma", ",", "digit", "Dezimalkomma")
        self.btn_key_comma.clicked.connect(self._comma)
        grid.addWidget(self.btn_key_comma, 3, 2)
        self.btn_ok = make_key("btn_ok", "OK", "primary", "Wert bestätigen")
        self.btn_ok.clicked.connect(self.confirm)
        grid.addWidget(self.btn_ok, 3, 3)
        return self.frm_keypad

    def _progress_text(self, index: int, parameter: ParameterDef) -> str:
        count = len(self.function.parameters)
        if not self.function.repeat_last:
            return f"Parameter {index + 1} von {count}"
        if index < count - 1:
            return f"Parameter {index + 1}"
        number = index - count + 2
        return f"{parameter.name} {number} · beliebig viele, abschließen mit „Fertig“"

    def _entry_text(self, index: int, parameter: ParameterDef, value: float) -> str:
        name = parameter.name
        count = len(self.function.parameters)
        if self.function.repeat_last and index >= count - 1:
            name = f"{name} {index - count + 2}"
        return f"{name}: {format_value(parameter, value)}"

    def _show_parameter(self) -> None:
        index = len(self._values)
        parameter = self.function.parameter(index, self._values)
        self._parameter = parameter
        self.lbl_progress.setText(self._progress_text(index, parameter))
        self.lbl_parameter.setText(parameter_title(parameter))
        if parameter.choices:
            self.lbl_range.setText("Bitte eine der Möglichkeiten wählen.")
        else:
            self.lbl_range.setText(f"Erlaubt: {parameter.range_text()}")
        self.lbl_unit.setText(parameter.unit)
        self.le_value.clear()
        self._hide_error()

        choosing = bool(parameter.choices)
        self.le_value.setVisible(not choosing)
        self.lbl_unit.setVisible(not choosing and bool(parameter.unit))
        self.frm_keypad.setVisible(not choosing)
        self.frm_choices.setVisible(choosing)
        self.btn_side.setEnabled(not choosing)
        self.btn_side.setVisible(not choosing)
        self._lock_keys(parameter)
        self._build_choices(parameter.choices)
        self._update_done()
        if choosing:
            self._choice_buttons[0].setFocus()
        else:
            self.le_value.setFocus()

    def _lock_keys(self, parameter: ParameterDef) -> None:
        """Sperrt Tasten, die für diesen Parameter nicht sinnvoll sind (/F120/)."""
        for digit, button in self.digit_keys.items():
            button.setEnabled(digit in parameter.digits)
        self.btn_key_comma.setEnabled(parameter.allows_decimal)
        self.btn_key_sign.setEnabled(parameter.allows_negative)

    def _build_choices(self, choices: tuple[str, ...]) -> None:
        for button in self._choice_buttons:
            self.lay_choices.removeWidget(button)
            button.deleteLater()
        self._choice_buttons = []
        columns = max(CHOICE_COLUMNS, -(-len(choices) // MAX_CHOICE_ROWS))
        for index, text in enumerate(choices):
            button = make_button(f"btn_choice_{index}", text, "digit")
            button.setMinimumHeight(52)
            button.clicked.connect(partial(self.choose, index))
            self.lay_choices.addWidget(button, index // columns, index % columns)
            self._choice_buttons.append(button)

    def _refresh_values(self) -> None:
        self.lst_values.clear()
        self.lst_values.addItems(self._entries)
        self.lst_values.scrollToBottom()
        has_entries = bool(self._entries)
        self.lbl_values_title.setVisible(has_entries)
        self.lst_values.setVisible(has_entries)
        rows = max(1, min(VALUE_ROWS, len(self._entries)))
        row_height = self.lst_values.fontMetrics().height() + 6
        frame = 2 * self.lst_values.frameWidth() + 6
        self.lst_values.setFixedHeight(rows * row_height + frame)

    def _update_done(self) -> None:
        if not self.function.repeat_last:
            return
        count = len(self._values)
        typed = bool(self.le_value.text().strip()) and not self._parameter.choices
        complete = self.function.is_complete(count) or (
            typed and self.function.is_complete(count + 1)
        )
        self.btn_done.setEnabled(complete)

    def clear_input(self) -> None:
        self.le_value.clear()
        self._hide_error()
        self.le_value.setFocus()

    def confirm(self) -> bool:
        """OK: Wert lesen, prüfen und zum nächsten Parameter gehen (/F130/, /F140/)."""
        if self._parameter.choices:
            return False
        try:
            value = parse_number(self.le_value.text())
        except ValidationError as error:
            self._show_error(f"{error} Erlaubt: {self._parameter.range_text()}.")
            return False
        return self._commit(value)

    def choose(self, index: int) -> bool:
        """Auswahl-Schaltfläche: Index des Eintrags als Wert übernehmen."""
        return self._commit(float(index))

    def finish(self) -> None:
        """„Fertig“ bei Funktionen mit beliebig vielen Werten (z. B. Noten)."""
        if self.le_value.text().strip() and not self._parameter.choices and not self.confirm():
            return
        if not self.function.is_complete(len(self._values)):
            self._show_error("Es fehlen noch Eingaben.")
            return
        self.accept()

    def _commit(self, value: float) -> bool:
        parameter = self._parameter
        try:
            parameter.check(value)
        except CalculatorError as error:
            message = str(error)
            if parameter.range_text() not in message:
                message = f"{message} Erlaubt: {parameter.range_text()}."
            self._show_error(message)
            return False
        if self.function.check is not None:
            try:
                self.function.check([*self._values, value])
            except CalculatorError as error:
                self._show_error(str(error))
                return False
        self._entries.append(self._entry_text(len(self._values), parameter, value))
        self._values.append(value)
        self._refresh_values()
        if not self.function.repeat_last and self.function.is_complete(len(self._values)):
            self.accept()
            return True
        self._show_parameter()
        return True

    def help_text(self) -> str:
        """Hilfetext zum Berechnungsweg plus aktuellem Definitionsbereich (/F160/)."""
        parameter = self._parameter
        parts = []
        if self.function.help_text.strip():
            parts.append(self.function.help_text.strip())
        if parameter.choices:
            allowed = ", ".join(parameter.choices)
            parts.append(f"Aktuelle Eingabe: {parameter_title(parameter)}\nAuswahl: {allowed}")
        else:
            parts.append(
                f"Aktuelle Eingabe: {parameter_title(parameter)}\n"
                f"Erlaubt: {parameter.range_text()}\n\n"
                "Zahlen mit Komma als Dezimaltrennzeichen eingeben (Punkt geht auch). "
                "Mit „Nebenrechnung“ lässt sich ein Wert vorher mit dem Grundrechner ausrechnen."
            )
        return "\n\n".join(parts)

    def show_help(self) -> None:
        QtWidgets.QMessageBox.information(self, f"Hilfe: {self.function.title}", self.help_text())

    def open_side_calculation(self) -> None:
        """Nebenrechnung starten; Ergebnis übernehmen oder verwerfen (/F150/)."""
        if self._parameter.choices:
            return
        dialog = SideCalculatorDialog(
            self, self.on_side_calculation, target=parameter_title(self._parameter)
        )
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            if accepted and dialog.result_value is not None:
                self.le_value.setText(format_number(dialog.result_value))
                set_state(self.le_value, "")
        finally:
            dialog.deleteLater()
        self.le_value.setFocus()

    def _show_error(self, message: str) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.show()
        if not self._parameter.choices:
            set_state(self.le_value, "error")
            self.le_value.selectAll()
            self.le_value.setFocus()

    def _show_hint(self, message: str) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.show()

    def _hide_error(self) -> None:
        self.lbl_error.clear()
        self.lbl_error.hide()
        set_state(self.le_value, "")

    def _blocked(self, what: str) -> None:
        self._show_hint(f"{what} ist hier nicht möglich. Erlaubt: {self._parameter.range_text()}.")

    def _type(self, char: str) -> None:
        if char in DECIMAL_DIGITS:
            self._digit(char)
        elif char in ",.":
            self._comma()
        elif char in "-−±":
            self._toggle_sign()
        elif char == "+":
            self._make_positive()
        elif not char.isspace():
            self._blocked(f"„{char}“")

    def _digit(self, digit: str) -> None:
        if digit not in self._parameter.digits:
            self._blocked(f"Die Ziffer {digit}")
            return
        field = self.le_value
        at_start = not field.hasSelectedText() and field.cursorPosition() == 0
        if at_start and field.text().startswith("-"):
            field.setCursorPosition(1)
        field.insert(digit)

    def _comma(self) -> None:
        if not self._parameter.allows_decimal:
            self._blocked("Ein Komma")
            return
        field = self.le_value
        if field.hasSelectedText():
            field.del_()
        if "," in field.text():
            return
        before = field.text()[: field.cursorPosition()]
        field.insert("0," if before in ("", "-") else ",")

    def _toggle_sign(self) -> None:
        if not self._parameter.allows_negative:
            self._blocked("Ein negatives Vorzeichen")
            return
        field = self.le_value
        text = field.text()
        position = field.cursorPosition()
        if text.startswith("-"):
            field.setText(text[1:])
            field.setCursorPosition(max(0, position - 1))
        else:
            field.setText("-" + text)
            field.setCursorPosition(position + 1)

    def _make_positive(self) -> None:
        field = self.le_value
        if field.text().startswith("-"):
            self._toggle_sign()

    def type_text(self, text: str) -> None:
        """Verarbeitet Zeichen so, als kämen sie von der Tastatur (mit allen Sperren)."""
        for char in text:
            self._type(char)

    def _paste(self) -> None:
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            self.type_text(clipboard.text().strip())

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
        if watched is self.le_value and event.type() == QtCore.QEvent.Type.KeyPress:
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self.reject()
                return True
            if self._handle_key(event):
                return True
        return bool(super().eventFilter(watched, event))

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        text = event.text()
        if not self._parameter.choices and text and text.isprintable():
            self.le_value.setFocus()
            self.type_text(text)
            return
        super().keyPressEvent(event)


def ask_values(
    function: BranchFunction,
    parent: QtWidgets.QWidget | None = None,
    on_side_calculation: SideCallback | None = None,
) -> list[float] | None:
    """Fragt alle Parameter von ``function`` ab; None, wenn der Benutzer abbricht (/T80/)."""
    dialog = InputDialog(function, parent, on_side_calculation)
    try:
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            return dialog.values()
        return None
    finally:
        dialog.deleteLater()


def _single_value(values: Sequence[float]) -> FunctionResult:
    return FunctionResult(task="", result=format_number(values[0]), value=values[0])


def zahl_abfragen(
    parameter: ParameterDef,
    parent: QtWidgets.QWidget | None = None,
    on_side_calculation: SideCallback | None = None,
) -> float | None:
    """Fragt genau einen Parameter ab (Klassendiagramm: Eingabemodul.zahlAbfragen)."""
    function = BranchFunction(
        key="zahl_abfragen",
        title=f"{parameter.name} eingeben",
        description="",
        help_text="Wert eingeben und mit „OK“ bestätigen.",
        parameters=(parameter,),
        compute=_single_value,
    )
    values = ask_values(function, parent, on_side_calculation)
    return None if values is None else values[0]
