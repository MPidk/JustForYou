"""Eingabemodul im Rechnerfenster: fragt die Parameter einer Funktion ab (/F100/-/F160/)."""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from decimal import Decimal
from functools import partial

from PyQt6 import QtCore, QtWidgets

from eingabemodul.input_base import PanelBase
from eingabemodul.input_keys import InputKeysMixin
from eingabemodul.input_layout import InputLayoutMixin
from eingabemodul.input_select import InputSelectMixin
from eingabemodul.input_values import (
    LIST_SEPARATORS,
    format_value,
    list_entries,
    parameter_title,
    parse_number,
)
from eingabemodul.side_calculator import SideCalculatorDialog
from eingabemodul.widgets import (
    DIALOG_STYLE,
    make_button,
    set_state,
)
from grundrechner.mod_calcbase import (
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
LIST_PLACEHOLDER = "z. B. 1, 2, 2, 3"
CHOICE_BUTTON_LIMIT = 6
PANEL_STYLE = (
    DIALOG_STYLE
    + "\nQScrollArea#scr_input, QWidget#wdg_input,"
    " QScrollArea#scr_input > QWidget#qt_scrollarea_viewport"
    " { background: transparent; border: none; }"
    "\nQWidget#grd_actions QPushButton, QWidget#grd_choices QPushButton"
    " { border-radius: 14px; padding: 0px 8px; }"
)


class InputPanel(InputKeysMixin, InputSelectMixin, InputLayoutMixin, PanelBase):
    """
    Eingabemodul nach Kap. 7.2 als einbettbares Feld ohne eigenes Fenster.

    ``start`` fragt die Parameter einer Branchenfunktion nacheinander ab: Name mit
    Einheit und Definitionsbereich, Fortschritt, bisherige Eingaben, gesperrte
    Tasten, Fehler direkt im Feld. Am Ende meldet ``finished`` die Werte (bei
    Auswahlen den Index), ``cancelled`` meldet den Abbruch. Danach ist das Feld
    inaktiv, bis ``start`` erneut aufgerufen wird. Nur die Nebenrechnung öffnet
    ein eigenes Fenster (/F150/). Der Inhalt scrollt, wenn die Höhe nicht reicht.

    Lange Auswahlen und Suchparameter (z. B. Aktien) erscheinen als Suchfeld mit
    Auswahlliste (``InputSelectMixin``); bei einer Suche ist der Wert das
    verschlüsselte Kürzel des Treffers.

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
        """Eingabebereich ohne laufende Eingabe anlegen und aufbauen."""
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
        self._init_select()
        self.setObjectName("pnl_input")
        self.setStyleSheet(PANEL_STYLE)
        self._set_idle()

    def start(
        self,
        function: BranchFunction,
        on_side_calculation: SideCallback | None = None,
        proposals: Sequence[Decimal] = (),
    ) -> None:
        """
        Beginnt die Abfrage der Parameter von ``function``.

        Eine laufende Eingabe wird dabei ohne Signal verworfen. Jede gültige
        Nebenrechnung meldet ``on_side_calculation(aufgabe, ergebnis)``.
        ``proposals`` sind Vorschläge für die Eingaben (z. B. die Werte einer
        Rechnung aus der Ergebnisliste): Sie stehen wie nach einem Zurückspringen
        im Feld bzw. sind vorgewählt und werden mit „Weiter“ bestätigt oder
        überschrieben.
        """
        self.function = function
        self.on_side_calculation = on_side_calculation
        self._values = []
        self._entries = []
        self._former = [to_decimal(value) for value in proposals]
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
        return parameter is not None and not parameter.is_choice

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
        if parameter.is_choice:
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
        if parameter.is_choice:
            return f"„{parameter.name}“ ist eine Auswahl."
        return self._problem(parameter, self._values, to_decimal(value))

    def show_choice_hint(self) -> None:
        """Hinweis, dass bei einer Auswahl kein Zahlenwert übernommen werden kann."""
        parameter = self.current_parameter()
        if parameter is None or not parameter.is_choice:
            return
        self._show_hint(
            f"„{parameter.name}“ ist eine Auswahl, hier lässt sich keine Zahl übernehmen. "
            "Bitte eine der Möglichkeiten wählen."
        )

    def _back_clicked(self) -> None:
        """Zur vorherigen Eingabe zurückgehen."""
        self.go_back()

    def _entry_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        """Zur angeklickten Eingabe in der Werteliste zurückgehen."""
        self.go_back(self.lst_values.row(item))

    def _set_idle(self) -> None:
        """Eingabe beenden und Felder sowie Aktionstasten sperren."""
        self._active = False
        self.wdg_input.setEnabled(False)
        self.grd_actions.setEnabled(False)

    def _require_function(self) -> BranchFunction:
        """Laufende Funktion; Fehler, wenn keine Eingabe gestartet ist."""
        if self.function is None:
            raise RuntimeError("Keine Eingabe gestartet.")
        return self.function

    def _list_mode(self) -> bool:
        """True, wenn der wiederholte letzte Parameter als Liste eingegeben werden darf."""
        function = self.function
        parameter = self.current_parameter()
        if function is None or parameter is None:
            return False
        if not (function.list_input and function.repeat_last):
            return False
        if parameter.is_choice:
            return False
        at_last_parameter = len(self._values) >= len(function.parameters) - 1
        return at_last_parameter

    def _progress_text(self, index: int, parameter: ParameterDef) -> str:
        """Fortschrittstext, z. B. „Parameter 2 von 3“."""
        function = self._require_function()
        count = len(function.parameters)
        if not function.repeat_last:
            return f"Parameter {index + 1} von {count}"
        if index < count - 1:
            return f"Parameter {index + 1}"
        number = index - count + 2
        return f"{parameter.name} {number} · beliebig viele, abschließen mit „Fertig“"

    def _entry_text(self, index: int, parameter: ParameterDef, value: Decimal) -> str:
        """Text eines eingegebenen Werts für die Werteliste."""
        function = self._require_function()
        name = parameter.name
        count = len(function.parameters)
        if function.repeat_last and index >= count - 1:
            name = f"{name} {index - count + 2}"
        if parameter.search is not None:
            hit_text = self.selection_text(value)
            if hit_text:
                return f"{name}: {hit_text}"
        return f"{name}: {format_value(parameter, value)}"

    def _show_parameter(self) -> None:
        """
        Nächsten Parameter abfragen: Texte setzen, passende Eingabe zeigen, Fokus setzen.

        Je nach Parameter gibt es drei Eingabewege: Zahlenfeld mit Tasten, eine
        Reihe Auswahlknöpfe (bis ``CHOICE_BUTTON_LIMIT`` Einträge) oder eine
        Auswahlliste zum Tippen (lange Listen und Suchen, „Dropdown“).
        """
        function = self._require_function()
        index = len(self._values)
        parameter = function.parameter(index, self._values)
        self._parameter = parameter
        listing = self._list_mode()
        former = self._former_value(index, parameter)
        dropdown = self._uses_dropdown(parameter)

        self.lbl_progress.setText(self._progress_text(index, parameter))
        self.lbl_parameter.setText(parameter_title(parameter))
        self.lbl_range.setText(self._range_hint(parameter, former, listing))
        self.lbl_unit.setText(parameter.unit)
        self.le_value.clear()
        self.le_value.setPlaceholderText(LIST_PLACEHOLDER if listing else "")
        self._hide_error()

        self._show_input_way(parameter, dropdown)
        self._lock_keys(parameter, listing)
        self._prepare_choices(parameter, index, dropdown)
        self._update_done()
        self.scr_input.verticalScrollBar().setValue(0)
        self._focus_input(index, former, dropdown)

    @staticmethod
    def _uses_dropdown(parameter: ParameterDef) -> bool:
        """True bei einer Suche oder bei mehr Auswahlen, als als Knöpfe Platz haben."""
        if parameter.search is not None:
            return True
        return len(parameter.choices) > CHOICE_BUTTON_LIMIT

    @staticmethod
    def _range_hint(parameter: ParameterDef, former: int | None, listing: bool) -> str:
        """Hinweiszeile unter dem Parameternamen: was erlaubt ist bzw. was zu tun ist."""
        if parameter.search is not None:
            return "Name oder Kürzel eingeben und einen Treffer wählen."
        if parameter.choices:
            if former is not None:
                return f"Bitte eine der Möglichkeiten wählen. Bisher: {parameter.choices[former]}."
            return "Bitte eine der Möglichkeiten wählen."
        if listing:
            return f"Erlaubt: {parameter.range_text()} · mehrere Werte mit Komma trennen"
        return f"Erlaubt: {parameter.range_text()}"

    def _show_input_way(self, parameter: ParameterDef, dropdown: bool) -> None:
        """Zahlenfeld mit Tasten, Auswahlknöpfe oder Auswahlliste ein- bzw. ausblenden."""
        typing = not parameter.is_choice
        buttons = parameter.is_choice and not dropdown
        self.le_value.setVisible(typing)
        self.lbl_unit.setVisible(typing and bool(parameter.unit))
        self.frm_keypad.setVisible(typing)
        self.grd_choices.setVisible(buttons)
        self.frm_select.setVisible(dropdown)
        self.btn_side.setEnabled(typing)
        self.btn_side.setVisible(typing)

    def _prepare_choices(self, parameter: ParameterDef, index: int, dropdown: bool) -> None:
        """Auswahlknöpfe anlegen oder die Auswahlliste mit dem früheren Wert vorbereiten."""
        if not dropdown:
            self._build_choices(parameter.choices)
            self._prepare_select(None, None)
            return
        self._build_choices(())
        former_raw = self._former[index] if index < len(self._former) else None
        self._prepare_select(parameter, former_raw)

    def _focus_input(self, index: int, former: int | None, dropdown: bool) -> None:
        """Fokus auf Auswahlliste, früher gewählten Knopf oder das vorbelegte Zahlenfeld."""
        buttons = self.grd_choices.buttons()
        if dropdown:
            self.cmb_choice.setFocus()
        elif buttons:
            chosen = former if former is not None else 0
            buttons[chosen].setFocus()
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
        shown = self._former[index:] if self._list_mode() else [self._former[index]]
        texts = [format_number(value) for value in shown]
        self.le_value.setText(", ".join(texts))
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
        self._former = self._values + self._proposals_after_current()
        self._values = self._values[:target]
        self._entries = self._entries[:target]
        self._refresh_values()
        self._show_parameter()
        return True

    def _proposals_after_current(self) -> list[Decimal]:
        """
        Vorschläge ab der aktuellen Eingabe: frühere Werte, Getipptes hat Vorrang.

        Im Listenmodus ersetzt die getippte Liste alle späteren Vorschläge, sonst
        nur den Vorschlag für die aktuelle Eingabe.
        """
        later = self._former[len(self._values) :]
        typed = self._typed_values()
        if typed is None:
            return later
        if self._list_mode():
            return typed
        return typed + later[1:]

    def _typed_values(self) -> list[Decimal] | None:
        """Gültig lesbare Zahlen im Feld; None bei leerem Feld, Auswahl oder Tippfehler."""
        text = self.le_value.text()
        if not self.accepts_numbers() or not text.strip():
            return None
        texts = [text]
        if self._list_mode():
            texts = [entry for _start, entry in list_entries(text)]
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
        """Auswahltasten für die Möglichkeiten des Parameters anlegen."""
        self.grd_choices.clear()
        for index, text in enumerate(choices):
            button = make_button(f"btn_choice_{index}", text, "choice")
            button.setAutoDefault(False)
            button.clicked.connect(partial(self.choose, index))
            self.grd_choices.add_button(button)

    def _refresh_values(self) -> None:
        """Werteliste mit den bisherigen Eingaben füllen und ein- oder ausblenden."""
        self.lst_values.clear()
        self.lst_values.addItems(self._entries)
        self.lst_values.scrollToBottom()
        has_entries = bool(self._entries)
        self.frm_values.setVisible(has_entries)
        self.lbl_values_title.setVisible(has_entries)
        self.lst_values.setVisible(has_entries)
        self.btn_back.setEnabled(has_entries)
        self._fit_values_list()

    def _update_done(self) -> None:
        """„Fertig“ freigeben, sobald bei Listen genug Werte eingegeben sind."""
        function = self.function
        if function is None or not function.repeat_last:
            return
        typed_count = self._typed_count()
        self.btn_done.setEnabled(function.is_complete(len(self._values) + typed_count))

    def _typed_count(self) -> int:
        """Anzahl der Werte, die gerade im Feld stehen (Liste: Einträge, sonst 0 oder 1)."""
        if not self.accepts_numbers():
            return 0
        text = self.le_value.text()
        if self._list_mode():
            return len(list_entries(text))
        if text.strip():
            return 1
        return 0

    def clear_input(self) -> None:
        """Eingabefeld leeren (Taste „C“)."""
        self.le_value.clear()
        self._hide_error()
        self.le_value.setFocus()

    def confirm(self) -> bool:
        """le_value lesen: Liste → _commit_list, sonst parse_number und _commit."""
        parameter = self.current_parameter()
        if parameter is None or parameter.is_choice:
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
        parameter = self.current_parameter()
        if parameter is None or self.frm_select.isHidden():
            return False
        value = self.selected_value()
        if value is None:
            what = "einen Treffer der Suche" if parameter.search is not None else "einen Eintrag"
            self._show_hint(f"Bitte zuerst {what} wählen.")
            return False
        return self._commit(value)

    def finish(self) -> bool:
        """„Fertig“ bei Funktionen mit beliebig vielen Werten (z. B. Noten)."""
        if not self._active:
            return False
        function = self._require_function()
        has_typed_number = bool(self.le_value.text().strip()) and self.accepts_numbers()
        if has_typed_number:
            confirmed = self.confirm()
            if not confirmed:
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
        """Eingabe abschließen und die Werte melden."""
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
        """Wert prüfen, übernehmen und zum nächsten Parameter oder Abschluss gehen."""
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
        """Wert und seinen Text für die Werteliste speichern."""
        function = self._require_function()
        index = len(self._values)
        parameter = function.parameter(index, self._values)
        self._entries.append(self._entry_text(index, parameter, value))
        self._values.append(value)

    def help_text(self) -> str:
        """Hilfetext zum Berechnungsweg plus aktuellem Definitionsbereich (/F160/)."""
        function = self._require_function()
        parts = []
        if function.help_text.strip():
            parts.append(function.help_text.strip())
        if self._parameter is not None:
            parts.extend(self._parameter_help(self._parameter))
        return "\n\n".join(parts)

    def _parameter_help(self, parameter: ParameterDef) -> list[str]:
        """Hilfeabsätze zur aktuellen Eingabe, je nach Suche, Auswahl oder Zahl."""
        title = f"Aktuelle Eingabe: {parameter_title(parameter)}"
        if parameter.search is not None:
            return [
                f"{title}\n"
                "Name oder Kürzel ins Suchfeld tippen; die Treffer erscheinen in der Liste "
                "darunter. Mit den Pfeiltasten oder der Liste wählen, „Weiter“ übernimmt."
            ]
        if parameter.choices:
            allowed = ", ".join(parameter.choices)
            return [f"{title}\nAuswahl: {allowed}"]
        paragraphs = [
            f"{title}\n"
            f"Erlaubt: {parameter.range_text()}\n\n"
            "Zahlen mit Komma als Dezimaltrennzeichen eingeben (Punkt geht auch). "
            "Mit „Nebenrechnung“ lässt sich ein Wert vorher mit dem Grundrechner ausrechnen. "
            "„Zurück“ oder ein Klick auf eine bisherige Eingabe ändert diese Eingabe."
        ]
        if self._list_mode():
            paragraphs.append(
                "Mehrere Werte lassen sich auf einmal eingeben, getrennt durch Komma, "
                "Semikolon oder Leerzeichen, z. B. „1, 2, 2, 3“. „Weiter“ übernimmt alle, "
                "„Fertig“ rechnet."
            )
        return paragraphs

    def show_help(self) -> None:
        """Hilfetext zur Funktion in einem Hinweisfenster zeigen."""
        if self.function is not None:
            QtWidgets.QMessageBox.information(
                self, f"Hilfe: {self.function.title}", self.help_text()
            )

    def open_side_calculation(self) -> None:
        """SideCalculatorDialog modal mit Prüffunktion; bei OK Wert per _put_value."""
        parameter = self.current_parameter()
        if parameter is None or parameter.is_choice:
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
        """Fehlermeldung zeigen und den fehlerhaften Teil im Feld markieren."""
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
        """Hinweis in der Meldungszeile zeigen."""
        self.lbl_error.setText(message)
        self.lbl_error.show()

    def _hide_error(self) -> None:
        """Meldung ausblenden und Fehlermarkierung entfernen."""
        self.lbl_error.clear()
        self.lbl_error.hide()
        set_state(self.le_value, "")

    def _blocked(self, what: str) -> None:
        """Hinweis zeigen, dass die Eingabe hier nicht geht, mit erlaubtem Bereich."""
        parameter = self.current_parameter()
        allowed = "" if parameter is None else f" Erlaubt: {parameter.range_text()}."
        self._show_hint(f"{what} ist hier nicht möglich.{allowed}")
