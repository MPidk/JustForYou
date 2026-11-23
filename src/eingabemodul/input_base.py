"""
Gemeinsame Grundlage der Teile des Eingabefelds.

``InputPanel`` setzt sich aus ``InputLayoutMixin`` (Aufbau und Größe) und
``InputKeysMixin`` (Tastatureingabe) zusammen; den Ablauf der Abfrage regelt
``InputPanel`` selbst. Hier steht der Zustand, den die Teile gemeinsam nutzen.
"""

from decimal import Decimal

from PyQt6 import QtCore, QtWidgets

from grundrechner.mod_calcbase import BranchFunction, ParameterDef


class PanelBase(QtWidgets.QWidget):
    """Gemeinsamer Zustand von Aufbau, Tastatureingabe und Ablauf des Eingabefelds."""

    function: BranchFunction | None
    key_size: tuple[int, int] | None
    le_value: QtWidgets.QLineEdit
    lbl_error: QtWidgets.QLabel
    frm_keypad: QtWidgets.QWidget
    _active: bool
    _values: list[Decimal]
    _parameter: ParameterDef | None
    _actions_pinned: bool
    _restyle_timer: QtCore.QTimer
