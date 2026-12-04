"""Grundrechner als Nebenrechner für das Eingabemodul (/F150/, /M60/)."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets, uic

from eingabemodul.widgets import (
    DIALOG_STYLE,
    is_printable,
    make_key,
    set_state,
    size_keypad,
)
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import CalculatorError, format_number, format_plain

NR_PREFIX = "NR: "
TAKE_TIP = "Ergebnis in das Eingabefeld übernehmen"
SIDE_STYLE = (
    "\nQPushButton#btn_discard, QPushButton#btn_take { border-radius: 14px; padding: 0px 16px; }"
)
DIGITS = "0123456789"
UI_FILE = Path(__file__).resolve().parent / "ui" / "side_calculator.ui"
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
RESULT_LINES = 1
ERROR_LINES = 2
ELLIPSIS = " …"
MESSAGE_EVENTS = (
    QtCore.QEvent.Type.Polish,
    QtCore.QEvent.Type.FontChange,
    QtCore.QEvent.Type.StyleChange,
)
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
    Fenster selbst. Esc oder „Verwerfen“ schließt es. Den Rahmen in der
    Akzentfarbe des Farbschemas setzt ``ui/retro.qss`` des Hauptfensters.

    Jede gültige Berechnung meldet ``on_calculation(NR_PREFIX + ausdruck, ergebnis)``,
    damit sie in der Ergebnisliste erscheint, auch wenn danach verworfen wird.
    Nach „Übernehmen“ steht der Wert in ``result_value``.

    ``validate(wert)`` nennt den Grund, warum ein Ergebnis nicht in die laufende
    Eingabe passt (z. B. eine Kommazahl bei der Fakultät), sonst ''. Dann bleibt
    „Übernehmen“ gesperrt und zeigt den Grund als Tooltip und im Dialog.

    Ergebnis- und Fehlerzeile haben einen festen Platz (``RESULT_LINES``,
    ``ERROR_LINES``), auch wenn sie leer oder ausgeblendet sind. So bleiben
    Ausdrucksfeld, Tasten, Knöpfe und Fenstergröße bei jeder Eingabe stehen.
    """

    lbl_target: QtWidgets.QLabel
    le_expression: QtWidgets.QLineEdit
    lbl_result: QtWidgets.QLabel
    lbl_error: QtWidgets.QLabel
    frm_keypad: QtWidgets.QWidget
    lay_keypad: QtWidgets.QGridLayout
    btn_take: QtWidgets.QPushButton
    btn_discard: QtWidgets.QPushButton

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        on_calculation: Callable[[str, str], None] | None = None,
        target: str = "",
        calculator: BasicCalculator | None = None,
        validate: Callable[[Decimal], str] | None = None,
    ) -> None:
        """Nebenrechner-Dialog mit Grundrechner und optionaler Wertprüfung anlegen."""
        super().__init__(parent)
        self._built = False
        self._error_message = ""
        self.on_calculation = on_calculation
        self.validate = validate
        self.calculator = calculator if calculator is not None else BasicCalculator()
        self.result_value: Decimal | None = None
        self.result_text = ""
        self.problem = ""
        self._just_calculated = False
        self.setWindowFlag(QtCore.Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(DIALOG_STYLE + SIDE_STYLE)
        self._build(target)
        self._built = True
        self._reserve_message_rows()
        self.le_expression.setFocus()

    def _build(self, target: str) -> None:
        """
        Aufbau aus ``ui/side_calculator.ui``.

        Die Tasten kommen aus ``KEYPAD`` und werden hier in das leere Tastenfeld
        der .ui-Datei eingetragen.
        """
        uic.loadUi(str(UI_FILE), self)
        policy = self.lbl_error.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.lbl_error.setSizePolicy(policy)
        hint = "Ausdruck eingeben und mit „=“ berechnen."
        self.lbl_target.setText(f"Für „{target}“. {hint}" if target else hint)
        self.le_expression.installEventFilter(self)
        self.le_expression.textChanged.connect(self._expression_changed)
        for row, keys in enumerate(KEYPAD):
            for column, (name, text, role, tooltip) in enumerate(keys):
                button = make_key(name, text, role, tooltip)
                button.clicked.connect(self._key_action(name, text))
                setattr(self, name, button)
                self.lay_keypad.addWidget(button, row, column)
        self.btn_discard.clicked.connect(self.reject)
        self.btn_take.setToolTip(TAKE_TIP)
        self.btn_take.clicked.connect(self.take)

    def _key_action(self, name: str, text: str) -> Callable[[], None]:
        """Aktion einer Taste: Löschen, Rücktaste oder Zeichen eintippen."""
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
        """„=“ rechnet; Operator setzt am Ergebnis an, Ziffer ersetzt es; sonst Fehler."""
        if char == "=":
            self.calculate()
        elif char in OPERATORS:
            self._insert_operator(char)
        elif char in DIGITS or char in ",.()":
            self._insert_number_part(char)
        elif not char.isspace():
            self._show_error(f"„{char}“ ist im Grundrechner nicht möglich.")

    def _insert_operator(self, char: str) -> None:
        """Rechenzeichen einfügen; direkt nach „=“ rechnet es mit dem Ergebnis weiter."""
        if self._just_calculated and self.result_value is not None:
            self.le_expression.setText(format_plain(self.result_value))
        self.le_expression.insert(OPERATORS[char])

    def _insert_number_part(self, char: str) -> None:
        """Ziffer, Komma oder Klammer einfügen; direkt nach „=“ beginnt ein neuer Ausdruck."""
        if self._just_calculated:
            self.le_expression.clear()
        if char == ".":
            char = ","
        self.le_expression.insert(char)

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
        self.problem = ""
        if value is not None and self.validate is not None:
            self.problem = self.validate(value)
        self.btn_take.setEnabled(value is not None and not self.problem)
        if not self.problem:
            self.btn_take.setToolTip(TAKE_TIP)
            return
        message = f"{self.result_text} lässt sich nicht übernehmen. {self.problem}"
        self.btn_take.setToolTip(message)
        self._set_error_text(message)
        self.lbl_error.show()

    def _set_error_text(self, message: str) -> None:
        """
        Meldung in die Fehlerzeile; was nicht in ihre feste Höhe passt, wird gekürzt.

        Die ganze Meldung steht dann im Tooltip der Zeile. Gekürzt wird erst, wenn
        das Fenster sichtbar ist und die Zeile ihre Breite hat, danach bei jeder
        Größenänderung neu.
        """
        self._error_message = message
        self.lbl_error.setToolTip(message)
        self._fit_error_text()

    def _fit_error_text(self) -> None:
        """Fehlertext so kürzen, dass er in die Meldungszeile passt."""
        label = self.lbl_error
        label.setText(self._error_message)
        if not self.isVisible():
            return
        words = self._error_message.split()
        while len(words) > 1 and _is_too_tall(label):
            words.pop()
            label.setText(" ".join(words) + ELLIPSIS)

    def _reserve_message_rows(self) -> None:
        """Feste Höhe für Ergebnis- und Fehlerzeile aus der aktuellen Schrift."""
        _fix_line_height(self.lbl_result, RESULT_LINES)
        _fix_line_height(self.lbl_error, ERROR_LINES)
        if self._error_message:
            self._fit_error_text()

    @override
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Fehlertext nach einer Größenänderung neu einpassen."""
        super().resizeEvent(event)
        if self._error_message:
            self._fit_error_text()

    @override
    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Fehlertext beim Anzeigen einpassen."""
        super().showEvent(event)
        if self._error_message:
            self._fit_error_text()

    @override
    def event(self, event: QtCore.QEvent) -> bool:
        """Bei Meldungsereignissen Platz für die Meldungszeilen reservieren."""
        handled = bool(super().event(event))
        if self._built and event.type() in MESSAGE_EVENTS:
            self._reserve_message_rows()
        return handled

    def take(self) -> None:
        """Übernimmt das letzte gültige und passende Ergebnis und schließt den Dialog."""
        if self.result_value is not None and not self.problem:
            self.accept()

    @override
    def reject(self) -> None:
        """Dialog ohne Ergebnis schließen."""
        self.result_value = None
        super().reject()

    def _expression_changed(self) -> None:
        """Altes Ergebnis verwerfen, sobald sich der Ausdruck ändert."""
        self._just_calculated = False
        self.result_value = None
        self.result_text = ""
        self.lbl_result.clear()
        self.problem = ""
        self.btn_take.setEnabled(False)
        self.btn_take.setToolTip(TAKE_TIP)

    def _show_error(self, message: str) -> None:
        """Fehlermeldung zeigen und den Ausdruck als fehlerhaft markieren."""
        self._set_error_text(message)
        self.lbl_error.show()
        set_state(self.le_expression, "error")

    def _hide_error(self) -> None:
        """Fehlermeldung ausblenden und Markierung entfernen."""
        self._error_message = ""
        self.lbl_error.clear()
        self.lbl_error.setToolTip("")
        self.lbl_error.hide()
        set_state(self.le_expression, "")

    def _paste(self) -> None:
        """Zwischenablage ohne Gleichheitszeichen eintippen."""
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            self.type_text(clipboard.text().replace("=", ""))

    def _handle_key(self, event: QtGui.QKeyEvent) -> bool:
        """Taste verarbeiten (Enter, Einfügen, Zeichen); True, wenn behandelt."""
        if event.key() in ENTER_KEYS:
            self.calculate()
            return True
        if event.matches(QtGui.QKeySequence.StandardKey.Paste):
            self._paste()
            return True
        text = event.text()
        if not is_printable(text):
            return False
        self.type_text(text)
        return True

    @override
    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """Tasten im Ausdrucksfeld abfangen: Esc schließt, sonst eigene Behandlung."""
        if watched is self.le_expression and event.type() == QtCore.QEvent.Type.KeyPress:
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self.reject()
                return True
            if self._handle_key(event):
                return True
        return bool(super().eventFilter(watched, event))

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Getippte Zeichen ins Ausdrucksfeld leiten."""
        text = event.text()
        if is_printable(text):
            self.le_expression.setFocus()
            self.type_text(text)
            return
        super().keyPressEvent(event)


def _is_too_tall(label: QtWidgets.QLabel) -> bool:
    """True, wenn der Text bei der aktuellen Breite mehr Höhe braucht, als das Label hat."""
    needed = label.heightForWidth(label.width())
    return needed > label.height()


def _fix_line_height(label: QtWidgets.QLabel, lines: int) -> None:
    """Label genau ``lines`` Textzeilen hoch machen, samt Rand und Innenabstand."""
    label.ensurePolished()
    margins = label.contentsMargins()
    frame = margins.top() + margins.bottom() + 2 * (label.margin() + label.frameWidth())
    label.setFixedHeight(lines * label.fontMetrics().lineSpacing() + frame)
