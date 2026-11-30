"""Tastatureingabe im Eingabefeld: Ziffern, Komma, Vorzeichen, Einfügen, Enter."""

from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.input_base import PanelBase
from eingabemodul.input_values import LIST_SEPARATORS
from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
)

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


class InputKeysMixin(PanelBase):
    """Tastatureingabe im Eingabefeld: Ziffern, Komma, Vorzeichen, Einfügen, Enter."""

    def type_text(self, text: str) -> None:
        """Verarbeitet Zeichen so, als kämen sie von der Tastatur (mit allen Sperren)."""
        if self.accepts_numbers():
            for char in text:
                self._type(char)

    def _type(self, char: str) -> None:
        """Getipptes Zeichen an die passende Eingabeaktion weitergeben."""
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
        """Erlaubte Ziffer einfügen, bei führendem Minus dahinter."""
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
        """Kommataste: in Listen Trennzeichen, sonst Dezimalkomma."""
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
        """Dezimalkomma einfügen, wenn erlaubt und noch keins vorhanden ist."""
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
        """Minus vor dem aktuellen Wert setzen oder entfernen."""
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
        """Vorhandenes Minus vor dem aktuellen Wert entfernen."""
        start = self._entry_start()
        if self.le_value.text()[start:].startswith("-"):
            self._toggle_sign()

    def _paste(self) -> None:
        """Text aus der Zwischenablage eintippen."""
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            self.type_text(clipboard.text().strip())

    def _press_enter(self) -> None:
        """Enter: Wert bestätigen, Auswahl übernehmen oder fokussierte Taste klicken."""
        if self.accepts_numbers():
            self.confirm()
        elif not self.frm_select.isHidden():
            self.choose_selected()
        else:
            focus = QtWidgets.QApplication.focusWidget()
            if focus in self.grd_choices.buttons() and isinstance(focus, QtWidgets.QPushButton):
                focus.click()

    def _handle_key(self, event: QtGui.QKeyEvent) -> bool:
        """Taste verarbeiten (Enter, Einfügen, Zeichen); True, wenn behandelt."""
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
        """Tasten im Eingabefeld abfangen: Esc bricht ab, sonst eigene Behandlung."""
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
        """Eigene Tastenkürzel vor den Kürzeln des Fensters beanspruchen."""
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
        elif not self.frm_select.isHidden() and text and text.isprintable():
            self.type_search(text)
            return True
        return False

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Tasten außerhalb des Eingabefelds ebenfalls auswerten."""
        if not self.handle_key(event):
            super().keyPressEvent(event)
