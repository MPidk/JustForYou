"""Grundrechner als Nebenrechner für das Eingabemodul (/F150/, /M60/)."""

from collections.abc import Callable
from decimal import Decimal
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.widgets import (
    DIALOG_STYLE,
    FIELD_MIN_HEIGHT,
    make_button,
    make_key,
    make_label,
    set_state,
    size_keypad,
)
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import CalculatorError, format_number, format_plain

NR_PREFIX = "NR: "
TAKE_TIP = "Ergebnis in das Eingabefeld übernehmen"
SIDE_STYLE = (
    "\nQDialog#dlg_side_calculator { border: 2px solid #FF9F0A; }"
    "\nQPushButton#btn_discard, QPushButton#btn_take { border-radius: 14px; padding: 0px 16px; }"
)
DIGITS = "0123456789"
OPERATORS = {
    "+": "+",
    "-": "−",
    "−": "−",
    "*": "×",
    "×": "×",
    "/": "÷",
    ":": "÷",
    "÷": "÷",
}
TO_ASCII = str.maketrans({"×": "*", "÷": "/", "−": "-", ",": "."})
ENTER_KEYS = (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter)
KEYPAD = (
    (
        ("btn_key_clear", "C", "func", "Löschen: Ausdruck leeren"),
        ("btn_key_open", "(", "func", "Klammer auf"),
        ("btn_key_close", ")", "func", "Klammer zu"),
        ("btn_key_divide", "÷", "op", "Geteilt durch"),
    ),
    (
        ("btn_key_7", "7", "digit", ""),
        ("btn_key_8", "8", "digit", ""),
        ("btn_key_9", "9", "digit", ""),
        ("btn_key_times", "×", "op", "Mal"),
    ),
    (
        ("btn_key_4", "4", "digit", ""),
        ("btn_key_5", "5", "digit", ""),
        ("btn_key_6", "6", "digit", ""),
        ("btn_key_minus", "−", "op", "Minus"),
    ),
    (
        ("btn_key_1", "1", "digit", ""),
        ("btn_key_2", "2", "digit", ""),
        ("btn_key_3", "3", "digit", ""),
        ("btn_key_plus", "+", "op", "Plus"),
    ),
    (
        ("btn_key_0", "0", "digit", ""),
        ("btn_key_comma", ",", "digit", "Dezimalkomma"),
        ("btn_key_backspace", "⌫", "func", "Rücktaste: letztes Zeichen löschen"),
        ("btn_key_equals", "=", "op", "Berechnen"),
    ),
)


class SideCalculatorDialog(QtWidgets.QDialog):
    """
    Nebenrechnung mit dem Grundrechner in einem rahmenlosen Fenster.

    Ohne Titelleiste lässt es sich nicht verschieben; der Titel steht im
    Fenster selbst. Esc oder „Verwerfen“ schließt es.

    Jede gültige Berechnung meldet ``on_calculation(NR_PREFIX + ausdruck, ergebnis)``,
    damit sie in der Ergebnisliste erscheint, auch wenn danach verworfen wird.
    Nach „Übernehmen“ steht der Wert in ``result_value``.

    ``validate(wert)`` nennt den Grund, warum ein Ergebnis nicht in die laufende
    Eingabe passt (z. B. eine Kommazahl bei der Fakultät), sonst ''. Dann bleibt
    „Übernehmen“ gesperrt und zeigt den Grund als Tooltip und im Dialog.
    """

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        on_calculation: Callable[[str, str], None] | None = None,
        target: str = "",
        calculator: BasicCalculator | None = None,
        validate: Callable[[Decimal], str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.on_calculation = on_calculation
        self.validate = validate
        self.calculator = calculator if calculator is not None else BasicCalculator()
        self.result_value: Decimal | None = None
        self.result_text = ""
        self.problem = ""
        self._just_calculated = False
        self.setObjectName("dlg_side_calculator")
        self.setWindowTitle("Nebenrechnung")
        self.setWindowFlag(QtCore.Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(DIALOG_STYLE + SIDE_STYLE)
        self._build(target)
        self.le_expression.setFocus()

    def _build(self, target: str) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        self.lbl_side_title = make_label("lbl_side_title", "Nebenrechnung", "heading")
        layout.addWidget(self.lbl_side_title)
        hint = "Ausdruck eingeben und mit „=“ berechnen."
        if target:
            hint = f"Für „{target}“. {hint}"
        self.lbl_target = make_label("lbl_target", hint, "hint")
        layout.addWidget(self.lbl_target)

        self.le_expression = QtWidgets.QLineEdit()
        self.le_expression.setObjectName("le_expression")
        self.le_expression.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.le_expression.setMinimumHeight(FIELD_MIN_HEIGHT)
        self.le_expression.setPlaceholderText("z. B. 12 × 3")
        self.le_expression.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
        self.le_expression.setAcceptDrops(False)
        self.le_expression.installEventFilter(self)
        self.le_expression.textChanged.connect(self._expression_changed)
        layout.addWidget(self.le_expression)

        self.lbl_result = make_label("lbl_result")
        self.lbl_result.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.lbl_result)
        self.lbl_error = make_label("lbl_error", role="")
        self.lbl_error.setProperty("state", "error")
        self.lbl_error.hide()
        layout.addWidget(self.lbl_error)

        self.frm_keypad = QtWidgets.QWidget()
        self.frm_keypad.setObjectName("frm_keypad")
        grid = QtWidgets.QGridLayout(self.frm_keypad)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        for row, keys in enumerate(KEYPAD):
            for column, (name, text, role, tooltip) in enumerate(keys):
                button = make_key(name, text, role, tooltip)
                button.clicked.connect(self._key_action(name, text))
                setattr(self, name, button)
                grid.addWidget(button, row, column)
        layout.addWidget(self.frm_keypad, 1)

        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(10)
        self.btn_discard = make_button(
            "btn_discard", "Verwerfen", tooltip="Nebenrechnung schließen, nichts übernehmen"
        )
        self.btn_discard.clicked.connect(self.reject)
        self.btn_take = make_button("btn_take", "Übernehmen", "primary", TAKE_TIP)
        self.btn_take.setEnabled(False)
        self.btn_take.clicked.connect(self.take)
        buttons.addWidget(self.btn_discard)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_take)
        layout.addLayout(buttons)

    def _key_action(self, name: str, text: str) -> Callable[[], None]:
        if name == "btn_key_clear":
            return self.clear
        if name == "btn_key_backspace":
            return self.le_expression.backspace
        return lambda: self.type_text(text)

    def set_key_size(self, key: int, gap: int) -> None:
        """Tasten so groß wie im Grundrechner (``key`` Pixel, ``gap`` Abstand)."""
        size_keypad(self.frm_keypad.layout(), key, gap)
        self.adjustSize()

    def expression(self) -> str:
        """Der eingegebene Ausdruck ohne Leerzeichen am Rand."""
        return self.le_expression.text().strip()

    def clear(self) -> None:
        """Ausdruck und Fehlermeldung löschen."""
        self.le_expression.clear()
        self._hide_error()

    def type_text(self, text: str) -> None:
        """Verarbeitet Zeichen von der Bildschirm- oder der physischen Tastatur."""
        for char in text:
            self._type(char)

    def _type(self, char: str) -> None:
        if char == "=":
            self.calculate()
            return
        if char in OPERATORS:
            if self._just_calculated and self.result_value is not None:
                self.le_expression.setText(format_plain(self.result_value))
            self.le_expression.insert(OPERATORS[char])
            return
        if char in DIGITS or char in ",.()":
            if self._just_calculated:
                self.le_expression.clear()
            self.le_expression.insert("," if char == "." else char)
            return
        if not char.isspace():
            self._show_error(f"„{char}“ ist im Grundrechner nicht möglich.")

    def calculate(self) -> bool:
        """Rechnet den Ausdruck aus; Fehler erscheinen im Dialog, ohne Eintrag (/M120/)."""
        if self._just_calculated:
            return True
        expression = self.expression()
        if not expression:
            self._show_error("Bitte zuerst einen Ausdruck eingeben.")
            return False
        try:
            result = self.calculator.calculate(expression.translate(TO_ASCII))
        except CalculatorError as error:
            self._show_error(str(error))
            return False
        except (ArithmeticError, ValueError):
            self._show_error("Der Ausdruck kann nicht berechnet werden.")
            return False
        self.result_value = result
        self.result_text = format_number(self.result_value)
        self._just_calculated = True
        self._hide_error()
        self.lbl_result.setText(f"= {self.result_text}")
        self._check_result()
        if self.on_calculation is not None:
            self.on_calculation(NR_PREFIX + expression, self.result_text)
        return True

    def _check_result(self) -> None:
        """Sperrt „Übernehmen“, wenn das Ergebnis nicht in die laufende Eingabe passt."""
        value = self.result_value
        self.problem = "" if value is None or self.validate is None else self.validate(value)
        self.btn_take.setEnabled(value is not None and not self.problem)
        if not self.problem:
            self.btn_take.setToolTip(TAKE_TIP)
            return
        message = f"{self.result_text} lässt sich nicht übernehmen. {self.problem}"
        self.btn_take.setToolTip(message)
        self.lbl_error.setText(message)
        self.lbl_error.show()

    def take(self) -> None:
        """Übernimmt das letzte gültige und passende Ergebnis und schließt den Dialog."""
        if self.result_value is not None and not self.problem:
            self.accept()

    @override
    def reject(self) -> None:
        self.result_value = None
        super().reject()

    def _expression_changed(self) -> None:
        self._just_calculated = False
        self.result_value = None
        self.result_text = ""
        self.lbl_result.clear()
        self.problem = ""
        self.btn_take.setEnabled(False)
        self.btn_take.setToolTip(TAKE_TIP)

    def _show_error(self, message: str) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.show()
        set_state(self.le_expression, "error")

    def _hide_error(self) -> None:
        self.lbl_error.clear()
        self.lbl_error.hide()
        set_state(self.le_expression, "")

    def _paste(self) -> None:
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            self.type_text(clipboard.text().replace("=", ""))

    def _handle_key(self, event: QtGui.QKeyEvent) -> bool:
        if event.key() in ENTER_KEYS:
            self.calculate()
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
        if watched is self.le_expression and event.type() == QtCore.QEvent.Type.KeyPress:
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self.reject()
                return True
            if self._handle_key(event):
                return True
        return bool(super().eventFilter(watched, event))

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        text = event.text()
        if text and text.isprintable():
            self.le_expression.setFocus()
            self.type_text(text)
            return
        super().keyPressEvent(event)
