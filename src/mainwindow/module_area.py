"""Modulbereich: Modulseiten, Eingabemodul, Ergebnistabelle, Hintergrundaufgaben."""

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any

from PyQt6 import QtCore, QtWidgets, sip
from PyQt6.QtGui import (
    QAction,
)

from database.storage import CalculationInputs
from eingabemodul.widgets import SOFT_HYPHEN, ButtonGrid, make_button
from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculatorError,
    FunctionResult,
    ResultItem,
    Series,
    format_number,
)
from mainwindow.background import BackgroundTask
from mainwindow.base import MainwindowBase
from mainwindow.chart import SeriesChart
from mainwindow.module_page import ModulePage, ModuleSwitch, make_label
from mainwindow.painting import ALIGN_LEFT, ALIGN_RIGHT, grouped
from mainwindow.shared import BASIC_BRANCH, MAX_DISPLAY_LENGTH, RESULT_PREFIX, STATUS_MESSAGE_TIME

SETTING_MODE = "mode/{key}"

MAX_INPUT_DISPLAY = 2000

ITEM_TEXT_LIMIT = 80

RESULT_HEADERS = ("Bezeichnung", "Wert")

PAGE_SIZE = 500

NOT_EDITABLE_MESSAGE = "Diese Rechnung lässt sich nicht bearbeiten, ihr Modul fehlt."


class ModuleAreaMixin(MainwindowBase):
    """Modulbereich: Modulseiten, Eingabemodul, Ergebnistabelle, Hintergrundaufgaben."""

    def _build_result_page(self) -> QtWidgets.QWidget:
        """Ergebnisseite mit Titel, Ergebnistabelle, Blätterbereich und Zurück-Taste bauen."""
        self.page_result = QtWidgets.QWidget()
        self.page_result.setObjectName("page_result")
        layout = QtWidgets.QVBoxLayout(self.page_result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.lbl_result_title = make_label("", "section")
        self.lbl_result_title.setObjectName("lbl_result_title")
        layout.addWidget(self.lbl_result_title)
        self.tbl_result = QtWidgets.QTableWidget(0, len(RESULT_HEADERS))
        self.tbl_result.setObjectName("tbl_result")
        self.tbl_result.setHorizontalHeaderLabels(RESULT_HEADERS)
        self.tbl_result.verticalHeader().hide()
        self.tbl_result.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_result.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tbl_result.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tbl_result.setShowGrid(False)
        self.tbl_result.setWordWrap(True)
        self.tbl_result.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = self.tbl_result.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(ALIGN_LEFT)
        rows = self.tbl_result.verticalHeader()
        rows.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tbl_result, 1)
        layout.addWidget(self._build_pages(), 1)
        self.grd_result_back = ButtonGrid("grd_result_back", 1)
        self.btn_result_back = make_button(
            "btn_result_back",
            "Zurück zur Tastatur",
            "tool",
            "Tabelle schließen und mit dem Grundrechner weiterrechnen",
        )
        self.btn_result_back.setAutoDefault(False)
        self.btn_result_back.clicked.connect(self.show_keypad)
        self.grd_result_back.add_button(self.btn_result_back, f"Zurück zur Tas{SOFT_HYPHEN}tatur")
        layout.addWidget(self.grd_result_back)
        return self.page_result

    def _build_pages(self) -> QtWidgets.QWidget:
        """Seitenweise Anzeige einer langen Liste (z. B. aller Primzahlen bis 1.000.000)."""
        self.frm_pages = QtWidgets.QWidget()
        self.frm_pages.setObjectName("frm_pages")
        layout = QtWidgets.QVBoxLayout(self.frm_pages)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.lbl_page = make_label("", "section")
        self.lbl_page.setObjectName("lbl_page")
        self.lbl_page.setWordWrap(True)
        layout.addWidget(self.lbl_page)
        self.te_page = QtWidgets.QPlainTextEdit()
        self.te_page.setObjectName("te_page")
        self.te_page.setReadOnly(True)
        self.te_page.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.te_page, 1)
        self.grd_pages = ButtonGrid("grd_pages", 4)
        for name, text, tip, step in (
            ("btn_page_first", "Erste Seite", "Zur ersten Seite", None),
            ("btn_page_prev", "Zurück", "Eine Seite zurück", -1),
            ("btn_page_next", "Weiter", "Eine Seite weiter", 1),
            ("btn_page_last", "Letzte Seite", "Zur letzten Seite", None),
        ):
            button = make_button(name, text, "tool", tip)
            button.setAutoDefault(False)
            button.clicked.connect(self._page_action(name, step))
            setattr(self, name, button)
            self.grd_pages.add_button(button)
        layout.addWidget(self.grd_pages)
        self.page_entries: tuple[str, ...] = ()
        self.page_label = ""
        self.page_index = 0
        self.frm_pages.hide()
        return self.frm_pages

    def _page_action(self, name: str, step: int | None) -> Callable[[], None]:
        """Aktion für eine Blättertaste der Modulseiten erzeugen."""

        def turn() -> None:
            """Zur ersten, letzten oder um step verschobenen Seite blättern."""
            if step is not None:
                self.show_page(self.page_index + step)
            elif name == "btn_page_first":
                self.show_page(0)
            else:
                self.show_page(self.page_count() - 1)

        return turn

    def page_count(self) -> int:
        """Anzahl der Seiten der Ergebnistabelle (mindestens 1)."""
        return max(1, -(-len(self.page_entries) // PAGE_SIZE))

    def show_page(self, index: int) -> None:
        """Seite ``index`` (ab 0) der langen Liste zeigen; außerhalb wird begrenzt."""
        count = self.page_count()
        self.page_index = max(0, min(index, count - 1))
        start = self.page_index * PAGE_SIZE
        shown = self.page_entries[start : start + PAGE_SIZE]
        total = len(self.page_entries)
        self.lbl_page.setText(
            f"{self.page_label.upper()} · SEITE {self.page_index + 1} VON {count} · "
            f"NR. {grouped(start + 1)} BIS {grouped(start + len(shown))} VON {grouped(total)}"
        )
        self.te_page.setPlainText(", ".join(shown))
        self.te_page.verticalScrollBar().setValue(0)
        first = self.page_index == 0
        last = self.page_index == count - 1
        self.btn_page_first.setEnabled(not first)
        self.btn_page_prev.setEnabled(not first)
        self.btn_page_next.setEnabled(not last)
        self.btn_page_last.setEnabled(not last)

    def show_keypad(self) -> None:
        """Tastatur des Grundrechners zeigen (beendet keine laufende Eingabe)."""
        if self.stk_calc.currentWidget() is self.page_result:
            self._show_calc_page(self.page_keypad)

    def _show_calc_page(self, page: QtWidgets.QWidget) -> None:
        """
        Seite im Rechnergehäuse zeigen und Tasten und Display neu einpassen.

        Eingabefeld und Ergebnistabelle liegen im Grundrechner; ist er
        eingeklappt, klappt er dafür auf.
        """
        if page is not self.page_keypad and self.calculator_collapsed:
            self.set_calculator_collapsed(False)
        self._select_calc_page(page)
        self.fit_timer.start()

    def _select_calc_page(self, page: QtWidgets.QWidget) -> None:
        """Während einer Parametereingabe ist die Anzeige ausgeblendet; das Feld hat alle Höhe."""
        self.stk_calc.setCurrentWidget(page)
        self.te_calc_display.setVisible(page is not self.input_panel)

    @staticmethod
    def _paged(item: ResultItem) -> bool:
        """True für lange Listen, die gekürzt würden und deshalb seitenweise erscheinen."""
        return bool(item.entries) and len(item.text) > MAX_INPUT_DISPLAY

    def _show_result_table(self, title: str, items: Sequence[ResultItem]) -> None:
        """
        Ergebnis mit mehreren Werten als Tabelle „Bezeichnung | Wert“ unter der Anzeige.

        Eine lange Liste (``ResultItem.entries``) steht nicht gekürzt in der
        Tabelle, sondern vollständig darunter, aufgeteilt in Seiten zu
        ``PAGE_SIZE`` Einträgen.
        """
        paged = next((item for item in items if self._paged(item)), None)
        rows = [item for item in items if item is not paged]
        self.lbl_result_title.setText(title.upper())
        self.tbl_result.setRowCount(len(rows))
        for row, item in enumerate(rows):
            label = QtWidgets.QTableWidgetItem(item.label)
            value = QtWidgets.QTableWidgetItem(self._shortened(item.text))
            value.setTextAlignment(ALIGN_RIGHT)
            value.setToolTip(self._shortened(item.text, MAX_DISPLAY_LENGTH))
            self.tbl_result.setItem(row, 0, label)
            self.tbl_result.setItem(row, 1, value)
        self.tbl_result.scrollToTop()
        self.frm_pages.setVisible(paged is not None)
        self.page_entries = () if paged is None else paged.entries
        self.page_label = "" if paged is None else paged.label
        if paged is not None:
            self.show_page(0)
        self._fit_result_table()
        self._show_calc_page(self.page_result)

    def _fit_result_table(self) -> None:
        """Neben einer seitenweisen Liste ist die Tabelle nur so hoch wie ihre Zeilen."""
        table = self.tbl_result
        if self.frm_pages.isHidden():
            table.setMaximumHeight(QtWidgets.QWIDGETSIZE_MAX)
            return
        table.resizeRowsToContents()
        rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
        header = table.horizontalHeader().sizeHint().height()
        table.setMaximumHeight(rows + header + 2 * table.frameWidth())

    @staticmethod
    def _shortened(text: str, limit: int = MAX_INPUT_DISPLAY) -> str:
        """Text auf die Höchstlänge kürzen, an einem Komma abgeschnitten mit „…“."""
        if len(text) <= limit:
            return text
        return text[:limit].rsplit(", ", 1)[0] + " …"

    def _setup_modules(self) -> None:
        """Je geladenem Modul eine Seite mit den Funktionen als große Schaltflächen."""
        self.module_pages: dict[str, ModulePage] = {}
        self.module_switch = ModuleSwitch()
        self.lay_modules.insertWidget(0, self.module_switch)
        for key, module in self.modules.items():
            page = ModulePage(module, self._stored_mode(key, module))
            page.function_clicked.connect(self._page_function_clicked)
            page.mode_changed.connect(self._page_mode_changed)
            self.stk_modules.addWidget(page)
            self.module_switch.add(key, module.title)
            self.module_pages[key] = page
        self._setup_charts()
        if not self.module_pages:
            self._add_empty_page()
        self.module_switch.setVisible(bool(self.module_pages))
        self.module_switch.selected.connect(self.stk_modules.setCurrentIndex)
        self.stk_modules.currentChanged.connect(self.module_switch.set_current)
        self.stk_modules.setCurrentIndex(0)
        self.module_switch.set_current(0)

    def show_module(self, key: str) -> None:
        """Seite eines geladenen Moduls zeigen."""
        self.stk_modules.setCurrentWidget(self.module_pages[key])

    def _add_empty_page(self) -> None:
        """Hinweisseite zeigen, wenn keine Branchenmodule enthalten sind."""
        page = QtWidgets.QWidget()
        page.setObjectName("page_no_modules")
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        layout.addWidget(make_label("Keine Branchenmodule", "heading"))
        layout.addWidget(
            make_label(
                "In dieser Ausgabe sind keine Branchenmodule enthalten. "
                "Der Grundrechner steht immer zur Verfügung.",
                "hint",
            )
        )
        layout.addStretch(1)
        self.stk_modules.addWidget(page)

    def _setup_charts(self) -> None:
        """Verlaufsdiagramm für jedes Modul, das eine Funktion mit Zeitreihe hat."""
        for key, module in self.modules.items():
            functions = module.all_functions()
            titles = [function.title for function in functions if function.shows_series]
            if not titles:
                continue
            chart = SeriesChart(f"Noch kein Verlauf: Funktion „{titles[0]}“ wählen.")
            self.module_pages[key].add_extra("VERLAUF", chart)
            self.charts[key] = chart

    def _module_key(self, page: object) -> str | None:
        """Schlüssel des Moduls zu einer Modulseite; None, wenn unbekannt."""
        return next((key for key, item in self.module_pages.items() if item is page), None)

    def _page_function_clicked(self, function: BranchFunction) -> None:
        """Angeklickte Funktion der sendenden Modulseite starten."""
        key = self._module_key(self.sender())
        if key is not None:
            self.start_function(key, function)

    def _page_mode_changed(self, mode: str) -> None:
        """Gewählten Modus speichern und das Funktionsmenü neu füllen."""
        key = self._module_key(self.sender())
        if key is None:
            return
        self.settings.setValue(SETTING_MODE.format(key=key), mode)
        self._fill_function_menu(key)

    def _stored_mode(self, key: str, module: BranchModule) -> str | None:
        """Gespeicherten Modus des Moduls, sonst den ersten; None ohne Modi."""
        if not module.modes:
            return None
        stored = self.settings.value(SETTING_MODE.format(key=key))
        return stored if stored in module.modes else module.modes[0]

    def start_function(
        self, key: str, function: BranchFunction, proposals: Sequence[Decimal] = ()
    ) -> None:
        """
        Funktion eines Branchenmoduls starten (Kap. 7.2).

        Das Eingabemodul ersetzt im Rechnergehäuse Tastatur und Anzeige und fragt
        die Parameter ab. Eine laufende Eingabe wird dabei verworfen. Gerechnet
        wird in ``_input_finished``. ``proposals`` stehen als Vorschläge in den
        Feldern (siehe ``InputPanel.start``).
        """
        page = self.module_pages[key]
        self.show_module(key)
        button = page.buttons.get(function.key)
        if button is not None and not button.isEnabled():
            self.status_bar.showMessage(f"„{function.title}“ läuft noch.", STATUS_MESSAGE_TIME)
            return
        self.pending_function = (key, function)
        self._show_calc_page(self.input_panel)
        self._set_shortcuts_enabled(False)
        self.input_panel.start(function, self._save_side_calculation, proposals)

    def editable_function(self, inputs: CalculationInputs) -> BranchFunction | None:
        """
        Die Funktion, mit der eine gespeicherte Rechnung entstand, oder None.

        None, wenn das Modul in dieser Ausgabe fehlt oder es Modus bzw. Funktion
        nicht mehr gibt.
        """
        module = self.modules.get(inputs.module)
        if module is None:
            return None
        if module.modes and inputs.mode not in module.modes:
            return None
        mode = inputs.mode if module.modes else None
        return next((f for f in module.functions(mode) if f.key == inputs.function), None)

    def edit_calculation(self, inputs: CalculationInputs) -> bool:
        """
        Gespeicherte Rechnung erneut bearbeiten (aus der Ergebnisliste).

        Zeigt das Modul (im Modus der Rechnung) und startet die Funktion; ihre
        früheren Eingaben stehen als Vorschläge in den Feldern. Eine laufende
        Eingabe wird verworfen. False, wenn die Funktion fehlt oder noch läuft.
        """
        function = self.editable_function(inputs)
        if function is None:
            self.status_bar.showMessage(NOT_EDITABLE_MESSAGE, STATUS_MESSAGE_TIME)
            return False
        page = self.module_pages[inputs.module]
        if inputs.mode is not None and page.mode != inputs.mode:
            page.mode_buttons[inputs.mode].setChecked(True)
        self.start_function(inputs.module, function, inputs.values)
        return self.input_panel.is_active()

    def _function_mode(self, key: str, function: BranchFunction) -> str | None:
        """Modus, zu dem ``function`` gehört; ohne Treffer der Modus der Modulseite."""
        module = self.modules[key]
        for mode in module.modes:
            if function in module.functions(mode):
                return mode
        return self.module_pages[key].mode

    def _close_input(self) -> tuple[str, BranchFunction] | None:
        """Eingabe schließen, Tastatur zeigen und die offene Funktion zurückgeben."""
        pending = self.pending_function
        self.pending_function = None
        self._show_calc_page(self.page_keypad)
        self._set_shortcuts_enabled(True)
        return pending

    def _input_cancelled(self) -> None:
        """Abbruch im Eingabemodul: kein Eintrag (/T80/), zurück zur Tastatur."""
        self._close_input()
        self.status_bar.showMessage("Berechnung abgebrochen.", STATUS_MESSAGE_TIME)

    def _input_finished(self, values: list[Decimal]) -> None:
        """
        Alle Parameter sind eingegeben: rechnen und das Ergebnis zeigen.

        Ein Rechenfehler erzeugt nur eine Meldung (/M120/). Funktionen mit
        Netzwerkzugriff laufen im Hintergrund.
        """
        pending = self._close_input()
        if pending is None:
            return
        key, function = pending
        button = self.module_pages[key].buttons.get(function.key)

        def show(result: FunctionResult) -> None:
            """Ergebnis der Funktion anzeigen."""
            self._show_function_result(key, function, values, result)

        if function.background:
            self._run_in_background(lambda: function.run(values), show, button)
            return
        try:
            result = function.run(values)
        except CalculatorError as error:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(error))
            return
        show(result)

    def _set_shortcuts_enabled(self, enabled: bool) -> None:
        """Während der Parametereingabe gehören die Tasten dem Eingabemodul."""
        for shortcut in self.key_shortcuts:
            shortcut.setEnabled(enabled)

    def _show_function_result(
        self,
        key: str,
        function: BranchFunction,
        values: Sequence[Decimal],
        result: FunctionResult,
    ) -> None:
        """
        Ergebnis speichern und zeigen.

        Ergebnisse mit mehreren Einzelwerten erscheinen zusätzlich als Tabelle
        statt der Tastatur; die Anzeige zeigt dann nur den wichtigsten Wert.
        Läuft gerade eine andere Eingabe, bleibt das Eingabemodul sichtbar.
        """
        inputs = CalculationInputs(
            key, function.key, self._function_mode(key, function), tuple(values)
        )
        self._save_calculation(
            result.task,
            result.result,
            self.modules[key].branch_name,
            self._stored_items(result),
            inputs,
        )
        self.last_result = result.value
        if len(result.items) > 1:
            self._show_result(result.task, self._main_text(result))
            if not self.input_panel.is_active():
                self._show_result_table(function.title, result.items)
        else:
            self._show_result(result.task, result.result)
        if function.shows_series:
            self._show_series(key, result.series)

    @staticmethod
    def _main_text(result: FunctionResult) -> str:
        """Text des Einzelwerts, der ``result.value`` ist (für die große Anzeige)."""
        for item in result.items:
            if item.value is not None and item.value == result.value:
                return item.text
        return format_number(result.value)

    @staticmethod
    def _stored_items(result: FunctionResult) -> tuple[ResultItem, ...]:
        """
        Einzelwerte für die Spalte ITEMS.

        Ohne Einzelwerte gilt ``value`` als einziger Wert. Lange Texte (z. B. die
        Primzahlliste) stehen schon im Ergebnistext und werden nicht doppelt
        gespeichert: ohne Zahlenwert entfällt der Eintrag, sonst bleibt nur der Wert.
        """
        items = result.items or (ResultItem("Ergebnis", result.result, result.value),)
        stored = []
        for item in items:
            if len(item.text) <= ITEM_TEXT_LIMIT:
                stored.append(item)
            elif item.value is not None:
                stored.append(ResultItem(item.label, "", item.value))
        return tuple(stored)

    def _show_result(self, task: str, result: str) -> None:
        """Aufgabe und gekürztes Ergebnis in der Anzeige des Grundrechners zeigen."""
        shown = result
        if len(shown) > MAX_INPUT_DISPLAY:
            shown = shown[:MAX_INPUT_DISPLAY].rsplit(", ", 1)[0] + " …"
        self._set_input(f"{task}\n{RESULT_PREFIX}{shown}")
        self.just_calculated = True
        self.showing_fraction = False

    def _show_series(self, key: str, series: Series | None) -> None:
        """Zeitreihe im Diagramm des Moduls zeigen; ohne (genug) Punkte wird es geleert."""
        chart = self.charts.get(key)
        if chart is None:
            return
        if series is None or len(series.points) < 2:
            chart.clear()
            return
        chart.set_series(series)

    def _save_side_calculation(self, task: str, result: str) -> None:
        """Nebenrechnung aus dem Eingabemodul; ``task`` beginnt bereits mit „NR: “."""
        self._save_calculation(task, result, BASIC_BRANCH)

    def _run_in_background(
        self,
        work: Callable[[], Any],
        on_finished: Callable[[Any], None],
        button: QtWidgets.QAbstractButton | None,
    ) -> None:
        """Arbeit im Hintergrund starten, Taste sperren und Ladehinweis zeigen."""
        if button is not None:
            button.setEnabled(False)
        self.status_bar.showMessage("Daten werden geladen …")
        task = BackgroundTask(work, on_finished, button)
        task.signals.finished.connect(self._background_finished)
        task.signals.failed.connect(self._background_failed)
        self.background_tasks.add(task)
        QtCore.QThreadPool.globalInstance().start(task)

    def _close_background_task(self, task: BackgroundTask) -> None:
        """Hintergrundauftrag abmelden, Taste freigeben und Hinweis entfernen."""
        self.background_tasks.discard(task)
        if task.button is not None and not sip.isdeleted(task.button):
            task.button.setEnabled(True)
        self.status_bar.clearMessage()

    def _background_finished(self, task: BackgroundTask, result: object) -> None:
        """
        Ergebnis einer Hintergrundaufgabe zeigen, solange das Fenster offen ist.

        Eine gesperrte Ergebnisliste ist kein Grund, das Ergebnis zu verwerfen:
        Es wird angezeigt und vorgemerkt wie jede andere Berechnung.
        """
        self._close_background_task(task)
        if not self.closed:
            task.on_finished(result)

    def _background_failed(self, task: BackgroundTask, message: str) -> None:
        """Auftrag beenden und den Fehler melden, solange das Fenster offen ist."""
        self._close_background_task(task)
        if not self.closed:
            QtWidgets.QMessageBox.warning(self, "Fehler", message)

    def _build_file_menu(self) -> None:
        """Datei: Neue Berechnung (aus den geladenen Modulen), Ergebnisliste löschen, Beenden."""
        self.module_menus: dict[str, QtWidgets.QMenu] = {}
        for key, module in self.modules.items():
            menu = self.menu_file_new.addMenu(module.title)
            menu.setObjectName(f"menu_new_{key}")
            self.module_menus[key] = menu
            self._fill_function_menu(key)
        self.menu_file_new.setEnabled(bool(self.modules))
        self.menu_file.addSeparator()
        self.act_clear_history = QAction("Ergebnisliste löschen …", self)
        self.act_clear_history.triggered.connect(self._clear_history)
        self.menu_file.addAction(self.act_clear_history)
        self.menu_file.addSeparator()
        self.act_quit = QAction("Beenden", self)
        self.act_quit.triggered.connect(self.close)
        self.menu_file.addAction(self.act_quit)

    def _fill_function_menu(self, key: str) -> None:
        """Menü des Moduls mit den Funktionen des aktuellen Modus füllen."""
        menu = self.module_menus[key]
        menu.clear()
        for function in self.module_pages[key].functions():
            action = menu.addAction(function.title)
            action.setStatusTip(function.description)
            action.triggered.connect(self._menu_function(key, function))

    def _menu_function(self, key: str, function: BranchFunction) -> Callable[[], None]:
        """Aktion zum Starten einer Funktion aus dem Menü erzeugen."""

        def start() -> None:
            """Funktion des Moduls starten."""
            self.start_function(key, function)

        return start
