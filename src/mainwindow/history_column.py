"""Ergebnisliste (rechte Spalte): Anzeige, Speichern, Übernehmen von Werten."""

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from html import escape

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtGui import (
    QStandardItem,
    QStandardItemModel,
)
from sqlcipher3 import dbapi2 as sqlite

from database.result_list import Entry
from database.storage import CalculationInputs
from eingabemodul.side_calculator import NR_PREFIX
from eingabemodul.widgets import confirm
from grundrechner.mod_calcbase import (
    ResultItem,
    format_number,
)
from grundrechner.mod_fractions import fraction_to_decimal
from mainwindow.base import MainwindowBase
from mainwindow.history_view import HistoryDelegate
from mainwindow.shared import (
    BASIC_BRANCH,
    BRANCH_ROLE,
    COUNT_ROLE,
    FRACTION_TEXT,
    MAX_DISPLAY_LENGTH,
    RESULT_ROLE,
    STATUS_MESSAGE_TIME,
    TIME_ROLE,
)

DAY_ROLE = QtCore.Qt.ItemDataRole.UserRole + 4

ITEMS_ROLE = QtCore.Qt.ItemDataRole.UserRole + 5

INPUTS_ROLE = QtCore.Qt.ItemDataRole.UserRole + 6

PLAIN_RESULT = re.compile(r"[-−]?[0-9]+(?:,[0-9]+)?(?:E[+-][0-9]+)?")

NO_VALUE_MESSAGE = "Dieser Eintrag enthält keinen Zahlenwert zum Übernehmen."

EDIT_CHOICE = "edit"

NO_NUMBER_HINT = "Hier ist eine Auswahl gefragt, kein Zahlenwert."

WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

TOOLTIP_FROM_LENGTH = 50


class HistoryMixin(MainwindowBase):
    """Ergebnisliste (rechte Spalte): Anzeige, Speichern, Übernehmen von Werten."""

    def _show_history_lock(self, locked: bool) -> None:
        """Sperrseite oder Ergebnisliste zeigen."""
        self.history_lock.setVisible(locked)
        self.tv_calc_history.setVisible(not locked)

    @property
    def connection(self) -> sqlite.Connection | None:
        """Geöffnete Datenbank der Ergebnisliste, None solange sie gesperrt ist."""
        return self.results.connection

    @property
    def pending_entries(self) -> list[tuple[str, str]]:
        """Berechnungen, die bei gesperrter Ergebnisliste vorgemerkt sind."""
        return self.results.pending

    def history_locked(self) -> bool:
        """True, solange die Ergebnisliste nicht mit dem Passwort geöffnet ist."""
        return self.results.locked

    def unlock_history(self, connection: sqlite.Connection) -> None:
        """
        Ergebnisliste entsperrt: Verbindung übernehmen.

        Die Berechnungen seit dem Start werden mit ihrer Uhrzeit nachgetragen.
        """
        self.results.open(connection)
        self.act_clear_history.setEnabled(True)
        self._show_history_lock(False)
        self.refresh_list()

    def _is_last_entry(self, calculation: str, result: str) -> bool:
        """True, wenn der neueste Eintrag genau diese Rechnung ist."""
        return self.results.last() == (calculation, result)

    def _clear_history(self) -> None:
        """Ergebnisliste nach Rückfrage löschen und neu anzeigen."""
        if self.connection is None:
            return
        if not confirm(
            self,
            "Ergebnisliste löschen",
            "Soll die gesamte Ergebnisliste gelöscht werden?",
            "Löschen",
        ):
            return
        self.results.clear()
        self.refresh_list()

    def _save_calculation(
        self,
        expression: str,
        value: str,
        branch: str,
        items: Sequence[ResultItem] = (),
        inputs: CalculationInputs | None = None,
    ) -> None:
        """
        Eintrag in der Ergebnisliste (``ResultList``).

        Ist die Ergebnisliste noch gesperrt, wird der Eintrag vorgemerkt und
        beim Entsperren gespeichert; angezeigt wird er erst dann. ``inputs``
        machen eine Modulrechnung später wieder bearbeitbar.
        """
        try:
            entry = self.results.add(expression, value, branch, items, inputs)
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Speichern in der Datenbank fehlgeschlagen:\n{e}"
            )
            return
        if self.results.locked:
            self._update_calculation_count()
            return
        self._add_history_entry(entry)

    def refresh_list(self) -> None:
        """Ergebnisliste neu aufbauen: Tage als Gruppen, der neueste Tag und Eintrag oben."""
        self.history_model.clear()
        days: dict[str, list[Entry]] = {}
        for entry in self.results.entries(MAX_DISPLAY_LENGTH + 1):
            days.setdefault(entry.created_on[:10], []).append(entry)
        for position, (day, entries) in enumerate(days.items()):
            header = QStandardItem(self._day_label(day))
            header.setData(day, DAY_ROLE)
            header.setData(len(entries), COUNT_ROLE)
            for entry in entries:
                header.appendRow(self._history_entry(entry))
            self.history_model.appendRow(header)
            if self.day_states.get(day, position == 0):
                self.tv_calc_history.expand(header.index())
        self._update_calculation_count()

    def _update_calculation_count(self) -> None:
        """Statuszeile mit Anzahl der Berechnungen bzw. Sperrhinweis aktualisieren."""
        if self.results.locked:
            waiting = self.results.count()
            text = "Ergebnisliste gesperrt"
            if waiting:
                text += f" · {waiting} neue Berechnung{'' if waiting == 1 else 'en'} vorgemerkt"
            self.status_calc_count.setText(text)
            return
        self.status_calc_count.setText(
            "gespeicherte Berechnungen: " + str(self.get_calculation_count())
        )

    def _add_history_entry(self, entry: Entry) -> None:
        """Eintrag oben unter seinem Tag einfügen, Tagesüberschrift ggf. anlegen."""
        day = entry.created_on[:10]
        header = self.history_model.item(0)
        if header is None or header.data(DAY_ROLE) != day:
            previous = header
            header = QStandardItem(self._day_label(day))
            header.setData(day, DAY_ROLE)
            header.setData(0, COUNT_ROLE)
            self.history_model.insertRow(0, header)
            self.tv_calc_history.setExpanded(header.index(), self.day_states.get(day, True))
            if previous is not None:
                is_open = self.day_states.get(previous.data(DAY_ROLE), False)
                self.tv_calc_history.setExpanded(previous.index(), is_open)

        header.insertRow(0, self._history_entry(entry))
        header.setData(header.data(COUNT_ROLE) + 1, COUNT_ROLE)
        self._update_calculation_count()

    @staticmethod
    def _history_entry(entry: Entry) -> QStandardItem:
        """Listeneintrag mit Rechnung, Ergebnis, Uhrzeit und Zusatzdaten bauen."""
        result = entry.result
        shortened = result
        if len(result) > MAX_DISPLAY_LENGTH:
            shortened = result[:MAX_DISPLAY_LENGTH] + " …"

        item = QStandardItem(entry.calculation)
        item.setData(shortened, RESULT_ROLE)
        item.setData(entry.created_on[11:16], TIME_ROLE)
        item.setData(entry.branch, BRANCH_ROLE)
        item.setData(tuple(entry.items), ITEMS_ROLE)
        item.setData(entry.inputs, INPUTS_ROLE)
        if len(entry.calculation) + len(result) > TOOLTIP_FROM_LENGTH:
            item.setToolTip(f"<p>{escape(entry.calculation)}<br><b>{escape(shortened)}</b></p>")
        return item

    @staticmethod
    def _day_label(day: str) -> str:
        """Tagesüberschrift wie „Heute, 30.11.2026“ oder Wochentag mit Datum."""
        value = date.fromisoformat(day)
        difference = (date.today() - value).days
        if difference == 0:
            name = "Heute"
        elif difference == 1:
            name = "Gestern"
        else:
            name = WEEKDAYS[value.weekday()]
        return f"{name}, {value.strftime('%d.%m.%Y')}"

    def _history_clicked(self, index: QtCore.QModelIndex) -> None:
        """Klick auf Eintrag auswerten bzw. Tag auf- oder zuklappen."""
        if index.parent().isValid():
            self._load_history_entry(index)
        else:
            self._toggle_day(index)

    def _load_history_entry(self, index: QtCore.QModelIndex) -> None:
        """
        Nach Rolle: Eingaben → _edit_or_take, Panel aktiv → Wert, Grundrechner → Ausdruck.

        Eine Modulrechnung mit gespeicherten Eingaben fragt per Menü, ob die ganze
        Rechnung bearbeitet (``_edit_or_take``) oder ein Wert übernommen werden soll.
        Während einer Parametereingabe kommt ein Wert des Eintrags ins Eingabefeld
        (geprüft wird mit „Weiter“). Sonst lädt ein Grundrechner-Eintrag (auch eine
        Nebenrechnung) seinen Ausdruck, alle anderen geben einen Wert ins Rechenfeld.
        Hat ein Eintrag mehrere Werte, fragt ein Menü, welcher gemeint ist.
        """
        inputs = index.data(INPUTS_ROLE)
        if isinstance(inputs, CalculationInputs) and self.editable_function(inputs) is not None:
            self._edit_or_take(index, inputs)
            return
        if self.input_panel.is_active():
            self._offer_history_value(index)
            return
        calculation = index.data().removeprefix(NR_PREFIX)
        is_basic = index.data(BRANCH_ROLE) == BASIC_BRANCH
        if is_basic and self._is_calculation(calculation):
            self.show_keypad()
            self._set_input(calculation)
            self.just_calculated = False
            self.showing_fraction = False
            return
        item = self._history_value(index)
        if item is not None and item.value is not None:
            self.show_keypad()
            self._insert_value(item.value)

    def _edit_or_take(self, index: QtCore.QModelIndex, inputs: CalculationInputs) -> None:
        """
        Menü per choose_item: EDIT_CHOICE öffnet edit_calculation, sonst Wert ins Panel/Feld.

        „Rechnung bearbeiten“ öffnet das Modul, die früheren Eingaben stehen in den
        Feldern. Ein Wert kommt wie bisher ins laufende Eingabefeld oder ins
        Rechenfeld. Ist gerade eine Auswahl gefragt, gibt es keinen Wert zu übernehmen.
        """
        function = self.editable_function(inputs)
        if function is None:
            return
        panel = self.input_panel
        choosing = panel.is_active() and not panel.accepts_numbers()
        items = [] if choosing else self._offered_items(index)
        rect = self.tv_calc_history.visualRect(index)
        position = self.tv_calc_history.viewport().mapToGlobal(rect.bottomLeft())
        hint = NO_NUMBER_HINT if choosing else NO_VALUE_MESSAGE
        picked = self.choose_item(items, position, function.title, hint)
        if picked == EDIT_CHOICE:
            self.edit_calculation(inputs)
        elif isinstance(picked, ResultItem) and picked.value is not None:
            if panel.is_active():
                panel.offer_value(picked.value)
            else:
                self.show_keypad()
                self._insert_value(picked.value)

    def _offer_history_value(self, index: QtCore.QModelIndex) -> None:
        """Wert des Eintrags dem aktiven Eingabefeld anbieten."""
        panel = self.input_panel
        if not panel.accepts_numbers():
            panel.show_choice_hint()
            return
        item = self._history_value(index)
        if item is not None and item.value is not None:
            panel.offer_value(item.value)

    def _offered_items(self, index: QtCore.QModelIndex) -> list[ResultItem]:
        """
        Die Werte, die ein Eintrag zum Übernehmen anbietet (leer, wenn keiner).

        Einträge ohne gespeicherte Einzelwerte (ältere Datenbanken, Grundrechner)
        bieten ihr Ergebnis an, wenn es eine reine Zahl ist.
        """
        items = [item for item in index.data(ITEMS_ROLE) or () if item.value is not None]
        if items:
            return items
        value = self._plain_result(index.data(RESULT_ROLE))
        if value is None:
            return []
        return [ResultItem("Ergebnis", index.data(RESULT_ROLE), value)]

    def _history_value(self, index: QtCore.QModelIndex) -> ResultItem | None:
        """Der Wert, den ein Eintrag zum Übernehmen anbietet, oder None (mit Meldung)."""
        items = self._offered_items(index)
        if not items:
            self.status_bar.showMessage(NO_VALUE_MESSAGE, STATUS_MESSAGE_TIME)
            return None
        if len(items) == 1:
            return items[0]
        rect = self.tv_calc_history.visualRect(index)
        position = self.tv_calc_history.viewport().mapToGlobal(rect.bottomLeft())
        picked = self.choose_item(items, position)
        return picked if isinstance(picked, ResultItem) else None

    def choose_item(
        self,
        items: Sequence[ResultItem],
        position: QtCore.QPoint,
        edit_title: str | None = None,
        empty_hint: str = NO_VALUE_MESSAGE,
    ) -> ResultItem | str | None:
        """
        QMenu: Bearbeiten-Eintrag, Titel, je Wert eine Action mit Index; exec, Ergebnis per data().

        Mit ``edit_title`` (Titel der Funktion) steht oben „Rechnung bearbeiten“;
        gewählt liefert es ``EDIT_CHOICE``. Ohne Werte erscheint ``empty_hint``.
        """
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("menu_take_value")
        menu.setToolTipsVisible(True)
        if edit_title is not None:
            edit = menu.addAction(f"Rechnung bearbeiten ({edit_title})")
            edit.setObjectName("act_edit_calculation")
            edit.setToolTip("Modul öffnen, die Eingaben der Rechnung stehen in den Feldern.")
            edit.setData(EDIT_CHOICE)
            menu.addSeparator()
        title = menu.addAction("Welcher Wert soll übernommen werden?" if items else empty_hint)
        title.setEnabled(False)
        if items:
            menu.addSeparator()
        for position_in_list, item in enumerate(items):
            shown = item.text or format_number(item.value or 0)
            action = menu.addAction(f"{item.label}: {shown}")
            action.setData(position_in_list)
        try:
            chosen = menu.exec(position)
            picked = None if chosen is None else chosen.data()
        finally:
            menu.deleteLater()
        if picked == EDIT_CHOICE:
            return EDIT_CHOICE
        return items[picked] if isinstance(picked, int) else None

    @staticmethod
    def _plain_result(text: str | None) -> Decimal | None:
        """Zahlenwert eines Ergebnistexts, der nur aus einer Zahl oder einem Bruch besteht."""
        cleaned = (text or "").strip()
        if PLAIN_RESULT.fullmatch(cleaned):
            return Decimal(cleaned.replace("−", "-").replace(",", "."))
        match = FRACTION_TEXT.fullmatch(cleaned)
        if match is None:
            return None
        sign, whole, numerator, denominator = match.groups()
        if int(denominator) == 0:
            return None
        value = int(whole or 0) + fraction_to_decimal(int(numerator), int(denominator))
        return -value if sign else value

    def _toggle_day(self, index: QtCore.QModelIndex) -> None:
        """Tag auf- oder zuklappen und den Zustand merken."""
        expanded = not self.tv_calc_history.isExpanded(index)
        self.day_states[index.data(DAY_ROLE)] = expanded
        self.tv_calc_history.setExpanded(index, expanded)

    def _setup_history(self) -> None:
        """Baumansicht der Ergebnisliste mit Modell und Zeichner einrichten."""
        self.history_model = QStandardItemModel(self)
        self.day_states: dict[str, bool] = {}
        self.tv_calc_history.setModel(self.history_model)
        self.tv_calc_history.setItemDelegate(HistoryDelegate(self.tv_calc_history))
        self.tv_calc_history.setHeaderHidden(True)
        self.tv_calc_history.setRootIsDecorated(False)
        self.tv_calc_history.setIndentation(0)
        self.tv_calc_history.setExpandsOnDoubleClick(False)
        self.tv_calc_history.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tv_calc_history.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tv_calc_history.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tv_calc_history.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tv_calc_history.viewport().setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.tv_calc_history.clicked.connect(self._history_clicked)

    def _close_db(self) -> None:
        """Datenbankverbindung der Ergebnisliste schließen."""
        self.results.close()

    def get_calculation_count(self) -> int:
        """Gespeicherte Einträge; gesperrt die Zahl der vorgemerkten Berechnungen."""
        return self.results.count()
