"""Konstanten, die mehrere Teile des Hauptfensters gemeinsam nutzen."""

import re

from PyQt6 import QtCore

BASIC_BRANCH = "Grundrechner"
SPLITTER_STRETCH = (0, 4, 5, 3)
CALC_COLUMN = 1
RESULT_ROLE = QtCore.Qt.ItemDataRole.UserRole
TIME_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
BRANCH_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2
COUNT_ROLE = QtCore.Qt.ItemDataRole.UserRole + 3
MAX_DISPLAY_LENGTH = 300
FRACTION_TEXT = re.compile(r"(-?)(?:([0-9]+) )?([0-9]+)/([0-9]+)")
FRACTION_IN_INPUT = re.compile(r"(?<![0-9,.])([0-9]+)/([0-9]*)")
STATUS_MESSAGE_TIME = 4000
RESULT_PREFIX = "= "

