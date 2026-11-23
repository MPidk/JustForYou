"""
Gemeinsame Grundlage der Teile des Hauptfensters.

``Mainwindow`` setzt sich aus ``CalculatorMixin`` (Grundrechner),
``HistoryMixin`` (Ergebnisliste) und ``ModuleAreaMixin`` (Modulbereich)
zusammen. Hier steht der Zustand, den diese Teile gemeinsam nutzen; gesetzt
wird er in ``Mainwindow.__init__``. Die Widgets aus ``ui/mainwindow.ui``
(``btn_calc_*``, ``te_calc_display`` …) legt ``uic.loadUi`` an.
"""

from decimal import Decimal

from PyQt6 import QtCore, QtGui, QtWidgets

from database.result_list import ResultList
from db_encryption.history_lock import HistoryLock
from eingabemodul.input_panel import InputPanel
from grundrechner.mod_calcbase import BranchFunction, BranchModule
from mainwindow.background import BackgroundTask
from mainwindow.chart import SeriesChart
from mainwindow.module_page import ModulePage


class MainwindowBase(QtWidgets.QMainWindow):
    """Gemeinsamer Zustand von Grundrechner, Ergebnisliste und Modulbereich."""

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
