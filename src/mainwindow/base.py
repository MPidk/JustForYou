"""
Gemeinsame Grundlage der Teile des Hauptfensters.

``Mainwindow`` setzt sich aus ``CalculatorMixin`` (Grundrechner),
``HistoryMixin`` (Ergebnisliste) und ``ModuleAreaMixin`` (Modulbereich)
zusammen. Hier steht der Zustand, den diese Teile gemeinsam nutzen; gesetzt
wird er in ``Mainwindow.__init__``. Die Widgets aus ``ui/mainwindow.ui``
(``btn_calc_*``, ``te_calc_display`` …) legt ``uic.loadUi`` an; die der Code
anspricht, stehen unten mit Typ. ``tests/test_ui_widgets.py`` prüft, dass sie
in der .ui-Datei mit genau dieser Klasse vorkommen.
"""

from collections.abc import Sequence
from decimal import Decimal

from PyQt6 import QtCore, QtGui, QtWidgets

from database.result_list import ResultList
from database.storage import CalculationInputs
from db_encryption.history_lock import HistoryLock
from eingabemodul.input_panel import InputPanel
from grundrechner.mod_calcbase import BranchFunction, BranchModule, NumberLike, ResultItem
from mainwindow.background import BackgroundTask
from mainwindow.chart import SeriesChart
from mainwindow.module_page import ModulePage


class MainwindowBase(QtWidgets.QMainWindow):
    """
    Gemeinsamer Zustand und Vertrag von Grundrechner, Ergebnisliste und Modulbereich.

    Die Methoden unten ruft ein Teil beim anderen auf; hier stehen sie mit Typ, damit
    der Vertrag zwischen den Teilen sichtbar ist und mypy ihn prüft.
    """

    results: ResultList
    modules: dict[str, BranchModule]
    module_pages: dict[str, ModulePage]
    charts: dict[str, SeriesChart]
    input_panel: InputPanel
    history_lock: HistoryLock
    settings: QtCore.QSettings
    status_bar: QtWidgets.QStatusBar
    status_calc_count: QtWidgets.QLabel
    last_result: Decimal | None
    input_text: str
    just_calculated: bool
    showing_fraction: bool
    key_size: int | None
    keypad_keys: list[QtWidgets.QPushButton]
    key_shortcuts: list[QtGui.QShortcut]
    background_tasks: set[BackgroundTask]
    calculator_collapsed: bool
    fit_timer: QtCore.QTimer
    pending_function: tuple[str, BranchFunction] | None
    closed: bool

    lay_main: QtWidgets.QHBoxLayout
    spl_main: QtWidgets.QSplitter
    frm_calc_body: QtWidgets.QFrame
    lay_calc_body: QtWidgets.QVBoxLayout
    lay_calc_header: QtWidgets.QHBoxLayout
    lay_calc_keypad: QtWidgets.QGridLayout
    stk_calc: QtWidgets.QStackedWidget
    page_keypad: QtWidgets.QWidget
    te_calc_display: QtWidgets.QTextEdit
    btn_calc_equals: QtWidgets.QPushButton
    btn_view_theme: QtWidgets.QPushButton
    wdg_modules: QtWidgets.QWidget
    lay_modules: QtWidgets.QVBoxLayout
    stk_modules: QtWidgets.QStackedWidget
    tv_calc_history: QtWidgets.QTreeView
    menu_file: QtWidgets.QMenu
    menu_file_new: QtWidgets.QMenu
    menu_view: QtWidgets.QMenu
    act_view_light: QtGui.QAction

    def _set_input(self, text: str) -> None:
        """Text ins Rechenfeld setzen und anzeigen. Umgesetzt in ``CalculatorMixin``."""
        raise NotImplementedError

    def _insert_value(self, value: NumberLike) -> None:
        """Wert ins Rechenfeld übernehmen. Umgesetzt in ``CalculatorMixin``."""
        raise NotImplementedError

    def _is_calculation(self, calculation: str) -> bool:
        """True bei gültigem Ausdruck ``calculation``. Umgesetzt in ``CalculatorMixin``."""
        raise NotImplementedError

    def _save_calculation(
        self,
        expression: str,
        value: str,
        branch: str,
        items: Sequence[ResultItem] = (),
        inputs: CalculationInputs | None = None,
    ) -> None:
        """Eintrag in der Ergebnisliste speichern. Umgesetzt in ``HistoryMixin``."""
        raise NotImplementedError

    def _is_last_entry(self, calculation: str, result: str) -> bool:
        """True, wenn der neueste Eintrag diese Rechnung ist. Umgesetzt in ``HistoryMixin``."""
        raise NotImplementedError

    def _clear_history(self) -> None:
        """Ergebnisliste nach Rückfrage löschen. Umgesetzt in ``HistoryMixin``."""
        raise NotImplementedError

    def show_keypad(self) -> None:
        """Im Rechnergehäuse wieder die Tastatur zeigen. Umgesetzt in ``ModuleAreaMixin``."""
        raise NotImplementedError

    def editable_function(self, inputs: CalculationInputs) -> BranchFunction | None:
        """Funktion zu gespeicherten Eingaben, None ohne das Modul. In ``ModuleAreaMixin``."""
        raise NotImplementedError

    def edit_calculation(self, inputs: CalculationInputs) -> bool:
        """Gespeicherte Rechnung im Eingabemodul öffnen. Umgesetzt in ``ModuleAreaMixin``."""
        raise NotImplementedError

    def set_calculator_collapsed(self, collapsed: bool, save: bool = True) -> bool:
        """Grundrechner ein- oder ausklappen. Umgesetzt in ``Mainwindow``."""
        raise NotImplementedError
