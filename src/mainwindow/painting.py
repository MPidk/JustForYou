"""Gemeinsame Hilfen für selbst gezeichnete Widgets (Ergebnisliste, Anzeige, Diagramm)."""

from PyQt6 import QtCore
from PyQt6.QtGui import QColor, QFontMetrics, QPainter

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


def grouped(number: int) -> str:
    """Ganze Zahl mit Tausenderpunkten, z. B. 78.498."""
    return f"{number:,}".replace(",", ".")


def stacked_fraction_width(metrics: QFontMetrics, numerator: str, denominator: str) -> int:
    """Breite eines gestapelten Bruchs (Zähler über Nenner) in Pixeln."""
    widest = max(metrics.horizontalAdvance(numerator), metrics.horizontalAdvance(denominator))
    return widest + 6


def draw_stacked_fraction(
    painter: QPainter,
    metrics: QFontMetrics,
    left: int,
    middle: int,
    numerator: str,
    denominator: str,
) -> int:
    """Zeichnet Zähler über Bruchstrich über Nenner ab ``left``; liefert die Breite."""
    width = stacked_fraction_width(metrics, numerator, denominator)
    height = metrics.height()
    painter.drawText(
        QtCore.QRect(left, middle - height - 1, width, height),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        numerator,
    )
    painter.drawLine(left, middle, left + width, middle)
    painter.drawText(
        QtCore.QRect(left, middle + 2, width, height),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        denominator,
    )
    return width

