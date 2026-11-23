"""Gemeinsame Hilfen für selbst gezeichnete Widgets (Ergebnisliste, Anzeige, Diagramm)."""

from PyQt6 import QtCore
from PyQt6.QtGui import QColor

ALIGN_LEFT = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
ALIGN_RIGHT = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
MUTED_SHARE = 0.6


def blend(first: QColor, second: QColor, share: float) -> QColor:
    """Mischfarbe: ``share`` Anteil von ``first``, der Rest von ``second``."""
    return QColor(
        round(first.red() * share + second.red() * (1 - share)),
        round(first.green() * share + second.green() * (1 - share)),
        round(first.blue() * share + second.blue() * (1 - share)),
    )
