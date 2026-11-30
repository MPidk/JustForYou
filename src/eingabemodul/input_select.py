"""
Auswahlliste zum Tippen: lange feste Listen filtern und Online-Suchen (z. B. Aktien).

Die Auswahlliste ``cmb_choice`` ist editierbar: Der Benutzer tippt direkt hinein,
darunter klappt eine Vorschlagsliste auf. Bei einer festen Liste (z. B. 30
Währungen) zeigt sie sofort alle Einträge, die den Text enthalten, ohne Netz. Bei
einem Suchparameter (``ParameterDef.search``) startet die Suche erst, wenn der
Benutzer kurz nicht tippt, und läuft im Thread-Pool, damit die Oberfläche nie
hängt; Antworten auf veraltete Suchtexte werden verworfen, Treffer
zwischengespeichert. Die Liste hat nie mehr als ``MAX_HITS`` Einträge und zeigt
höchstens ``MAX_VISIBLE_ITEMS`` Zeilen auf einmal, so bleibt das Aufklappen schnell.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from eingabemodul.input_base import PanelBase
from grundrechner.mod_calcbase import (
    ParameterDef,
    SearchFunction,
    SearchHit,
    ValidationError,
    decode_code,
    encode_code,
)

SEARCH_DELAY_MS = 400
SEARCH_MIN_LENGTH = 2
SEARCH_TIMEOUT = 5.0
SEARCH_CACHE_SIZE = 50
MAX_HITS = 50
MAX_VISIBLE_ITEMS = 12
MAX_CONTENTS_LENGTH = 28
FILTER_PLACEHOLDER = "Tippen zum Filtern, z. B. Dollar"
SEARCH_PLACEHOLDER = "Name oder Kürzel tippen, z. B. Apple oder SAP"


class SearchSignals(QtCore.QObject):
    """Meldet Treffer oder Fehlertext einer Suche zurück in den GUI-Thread."""

    done = QtCore.pyqtSignal(int, str, object, str)


class SearchTask(QtCore.QRunnable):
    """Führt eine Suche im Thread-Pool aus; ``generation`` erkennt veraltete Antworten."""

    def __init__(self, generation: int, search: SearchFunction, text: str) -> None:
        """Suchauftrag für einen Suchtext im Hintergrund anlegen."""
        super().__init__()
        self.generation = generation
        self.search = search
        self.text = text
        self.signals = SearchSignals()
        self.setAutoDelete(False)

    @override
    def run(self) -> None:
        """Suche ausführen und Treffer oder Fehlermeldung melden."""
        try:
            hits = tuple(self.search(self.text, SEARCH_TIMEOUT))[:MAX_HITS]
        except Exception as error:
            message = str(error) or "Die Suche ist fehlgeschlagen."
            self.signals.done.emit(self.generation, self.text, (), message)
        else:
            self.signals.done.emit(self.generation, self.text, hits, "")


class InputSelectMixin(PanelBase):
    """Auswahlliste zum Tippen für lange Listen und Online-Suchen."""

    def _init_select(self) -> None:
        """Auswahlliste zum Tippen mit Vervollständigung und Suchzeitgeber einrichten."""
        self._search_generation = 0
        self._search_tasks: set[SearchTask] = set()
        self._search_cache: dict[str, tuple[SearchHit, ...]] = {}
        self._hit_texts: dict[str, str] = {}
        self._search_hits_for = ""
        self._search_timer = QtCore.QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(self._run_search)

        combo = self.cmb_choice
        combo.setEditable(True)
        combo.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        combo.setMaxVisibleItems(MAX_VISIBLE_ITEMS)
        combo.view().setUniformItemSizes(True)
        combo.view().setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
        self.cmp_choice = QtWidgets.QCompleter(combo.model(), combo)
        self.cmp_choice.setObjectName("cmp_choice")
        self.cmp_choice.setCaseSensitivity(QtCore.Qt.CaseSensitivity.CaseInsensitive)
        self.cmp_choice.setFilterMode(QtCore.Qt.MatchFlag.MatchContains)
        self.cmp_choice.setMaxVisibleItems(MAX_VISIBLE_ITEMS)
        combo.setCompleter(self.cmp_choice)
        popup = self.cmp_choice.popup()
        if isinstance(popup, QtWidgets.QListView):
            popup.setUniformItemSizes(True)
            popup.setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
        edit = combo.lineEdit()
        edit.setObjectName("le_choice")
        edit.setClearButtonEnabled(True)
        edit.textEdited.connect(self._choice_edited)
        edit.installEventFilter(self)

    def _prepare_select(self, parameter: ParameterDef | None, former: Decimal | None) -> None:
        """Auswahlliste für ``parameter`` vorbereiten; None leert sie."""
        self._search_timer.stop()
        self._search_generation += 1
        self._search_hits_for = ""
        self._show_search_status("")
        edit = self.cmb_choice.lineEdit()
        if parameter is None:
            self._set_items([])
            return
        if parameter.search is not None:
            self.cmp_choice.setCompletionMode(
                QtWidgets.QCompleter.CompletionMode.UnfilteredPopupCompletion
            )
            edit.setPlaceholderText(SEARCH_PLACEHOLDER)
            code = self._former_code(former)
            hits = [] if code is None else [(self._hit_texts.get(code, code), code)]
            self._set_items(hits)
            if code is None:
                self.cmb_choice.setEditText("")
            else:
                self._search_hits_for = self.cmb_choice.currentText()
            edit.selectAll()
            return
        self.cmp_choice.setCompletionMode(QtWidgets.QCompleter.CompletionMode.PopupCompletion)
        edit.setPlaceholderText(FILTER_PLACEHOLDER)
        self._set_items([(choice, index) for index, choice in enumerate(parameter.choices)])
        if former is not None:
            self.cmb_choice.setCurrentIndex(self.cmb_choice.findData(int(former)))
        edit.selectAll()

    @staticmethod
    def _former_code(former: Decimal | None) -> str | None:
        """Kürzel aus einem früheren Wert lesen; None, wenn keins enthalten ist."""
        if former is None:
            return None
        try:
            return decode_code(former)
        except ValidationError:
            return None

    def _set_items(self, items: Sequence[tuple[str, object]], keep_text: bool = False) -> None:
        """Einträge (Text, Wert) in die Auswahlliste; ohne Zwischenzeichnen und Signale."""
        combo = self.cmb_choice
        edit = combo.lineEdit()
        text, cursor = edit.text(), edit.cursorPosition()
        combo.setUpdatesEnabled(False)
        combo.blockSignals(True)
        try:
            combo.clear()
            for label, data in items[:MAX_HITS]:
                combo.addItem(label, data)
            longest = max((len(label) for label, _data in items), default=1)
            combo.setMinimumContentsLength(min(longest, MAX_CONTENTS_LENGTH))
            combo.setCurrentIndex(-1 if keep_text or not items else 0)
            if keep_text:
                combo.setEditText(text)
                edit.setCursorPosition(cursor)
        finally:
            combo.blockSignals(False)
            combo.setUpdatesEnabled(True)

    def _choice_edited(self, text: str) -> None:
        """Getippter Text: feste Listen filtert der Vorschlag selbst, Suchen starten verzögert."""
        parameter = self.current_parameter()
        if parameter is None:
            return
        if parameter.search is None:
            self._show_search_status("" if self._matches(text) else "Keine passende Auswahl.")
            return
        self._search_generation += 1
        self._search_timer.stop()
        self._search_hits_for = ""
        if len(text.strip()) < SEARCH_MIN_LENGTH:
            self._set_items([], keep_text=True)
            self._show_search_status(f"Mindestens {SEARCH_MIN_LENGTH} Zeichen eingeben.")
            return
        cached = self._search_cache.get(self._cache_key(parameter, text))
        if cached is not None:
            self._show_hits(text, cached)
            return
        self._show_search_status("Suche läuft …")
        self._search_timer.start()

    def _matches(self, text: str) -> list[int]:
        """Zeilen der Liste, deren Text ``text`` enthält (ohne Groß-/Kleinschreibung)."""
        needle = text.strip().casefold()
        return [
            row
            for row in range(self.cmb_choice.count())
            if needle in self.cmb_choice.itemText(row).casefold()
        ]

    @staticmethod
    def _cache_key(parameter: ParameterDef, text: str) -> str:
        """Schlüssel für den Suchspeicher aus Parameter und Suchtext."""
        return f"{parameter.name}\n{text.strip().casefold()}"

    def _run_search(self) -> None:
        """Suche für den aktuellen Text im Thread-Pool starten (nach der Tipp-Pause)."""
        self._search_timer.stop()
        parameter = self.current_parameter()
        text = self.cmb_choice.currentText().strip()
        if parameter is None or parameter.search is None or len(text) < SEARCH_MIN_LENGTH:
            return
        task = SearchTask(self._search_generation, parameter.search, text)
        task.signals.done.connect(self._search_done)
        self._search_tasks.add(task)
        self._show_search_status("Suche läuft …")
        QtCore.QThreadPool.globalInstance().start(task)

    def _search_done(self, generation: int, text: str, hits: object, error: str) -> None:
        """Suchergebnis speichern und, falls noch aktuell, anzeigen oder Fehler melden."""
        self._search_tasks = {
            task for task in self._search_tasks if task.generation != generation
        }
        parameter = self.current_parameter()
        if parameter is None or parameter.search is None:
            return
        found: tuple[SearchHit, ...] = ()
        if isinstance(hits, tuple):
            found = tuple(hit for hit in hits if isinstance(hit, SearchHit))
        if not error:
            self._remember(self._cache_key(parameter, text), found)
        if generation != self._search_generation:
            return
        if error:
            self._set_items([], keep_text=True)
            self._show_search_status(error)
            return
        self._show_hits(text, found)

    def _remember(self, key: str, hits: tuple[SearchHit, ...]) -> None:
        """Treffer speichern; bei vollem Speicher den ältesten Eintrag verwerfen."""
        if len(self._search_cache) >= SEARCH_CACHE_SIZE:
            self._search_cache.pop(next(iter(self._search_cache)))
        self._search_cache[key] = hits

    def _show_hits(self, text: str, hits: tuple[SearchHit, ...]) -> None:
        """Treffer in die Liste und als aufgeklappten Vorschlag unter den getippten Text."""
        for hit in hits:
            self._hit_texts[hit.code] = hit.text
        self._set_items([(hit.text, hit.code) for hit in hits], keep_text=True)
        self._search_hits_for = text.strip()
        if not hits:
            self._show_search_status("Keine Treffer.")
            return
        self._show_search_status(f"{len(hits)} Treffer · Pfeiltasten oder Klick wählt")
        edit = self.cmb_choice.lineEdit()
        if edit.hasFocus():
            self.cmp_choice.setCompletionPrefix(edit.text())
            self.cmp_choice.complete()

    def _show_search_status(self, text: str) -> None:
        """Suchstatus anzeigen, bei leerem Text ausblenden."""
        self.lbl_search.setText(text)
        self.lbl_search.setVisible(bool(text))

    def type_search(self, text: str) -> None:
        """Zeichen von außerhalb (z. B. aus dem Hauptfenster) in die Auswahlliste tippen."""
        edit = self.cmb_choice.lineEdit()
        edit.setFocus()
        edit.insert(text)

    def search_pending(self) -> bool:
        """True, solange auf eine Antwort der Suche gewartet wird."""
        return self._search_timer.isActive() or any(
            task.generation == self._search_generation for task in self._search_tasks
        )

    def _selected_row(self) -> int:
        """
        Gewählte Zeile: der Eintrag mit genau dem getippten Text.

        Sonst bei einer festen Liste der erste passende Eintrag, bei einer Suche der
        erste Treffer zum aktuellen Text; -1, wenn nichts passt.
        """
        combo = self.cmb_choice
        text = combo.currentText()
        exact = combo.findText(text, QtCore.Qt.MatchFlag.MatchFixedString)
        if exact >= 0:
            return exact
        parameter = self.current_parameter()
        if parameter is not None and parameter.search is not None:
            current = bool(text.strip()) and text.strip() == self._search_hits_for
            return 0 if current and combo.count() else -1
        matches = self._matches(text)
        return matches[0] if matches else -1

    def selected_value(self) -> Decimal | None:
        """Wert des gewählten Eintrags (Index oder verschlüsseltes Kürzel); None ohne Auswahl."""
        row = self._selected_row()
        if row < 0:
            return None
        data = self.cmb_choice.itemData(row)
        if isinstance(data, str):
            return encode_code(data)
        if isinstance(data, int):
            return Decimal(data)
        return None

    def selection_text(self, value: Decimal) -> str | None:
        """Angezeigter Text eines gewählten Suchtreffers (für „Bisherige Eingaben“)."""
        code = self._former_code(value)
        return None if code is None else self._hit_texts.get(code)

    def _choice_key(self, event: QtGui.QKeyEvent) -> bool:
        """Tasten in der Auswahlliste: Enter wählt (oder sucht sofort), Esc bricht ab."""
        key = event.key()
        if key == QtCore.Qt.Key.Key_Escape:
            self.cancel()
        elif key in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            if self._search_timer.isActive():
                self._run_search()
            elif not self.search_pending():
                self.choose_selected()
        else:
            return False
        return True

    @override
    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """
        Tasten im Textfeld der Auswahlliste abfangen.

        Die Reihenfolge der Bedingungen ist wichtig: Beim Aufbau gibt es die Auswahlliste
        noch nicht, und eine Ausnahme in ``eventFilter`` beendet unter PyQt6 das Programm.
        """
        if (
            event.type() == QtCore.QEvent.Type.KeyPress
            and isinstance(event, QtGui.QKeyEvent)
            and self._active
            and hasattr(self, "cmp_choice")
            and watched is self.cmb_choice.lineEdit()
            and self._choice_key(event)
        ):
            return True
        return bool(super().eventFilter(watched, event))
