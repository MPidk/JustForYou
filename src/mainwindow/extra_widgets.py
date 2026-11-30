"""Kleine Widgets des Hauptfensters: senkrechte Beschriftung und grauer Filter."""

from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtGui import (
    QColor,
    QPainter,
    QPalette,
)

DIM_COLOR = QColor(110, 110, 110, 150)


class VerticalLabel(QtWidgets.QLabel):
    """Beschriftung, von unten nach oben gelesen (für den eingeklappten Grundrechner)."""

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Bevorzugte Größe mit getauschter Breite und Höhe."""
        return super().sizeHint().transposed()

    @override
    def minimumSizeHint(self) -> QtCore.QSize:
        """Mindestgröße mit getauschter Breite und Höhe."""
        return super().minimumSizeHint().transposed()

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        """Text um 90 Grad gedreht zeichnen."""
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.translate(0, self.height())
        painter.rotate(-90)
        area = QtCore.QRect(0, 0, self.height(), self.width())
        painter.drawText(area, QtCore.Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


class DimOverlay(QtWidgets.QWidget):
    """Grauer Filter über dem ganzen Hauptfenster, solange ein Nebenfenster offen ist."""

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        """Verborgene Abdunklung über dem Elternfenster anlegen."""
        super().__init__(parent)
        self.setObjectName("wdg_dim")
        self.hide()

    def cover(self) -> None:
        """Über das ganze Elternfenster legen und nach vorn holen."""
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        """Fläche halbtransparent abdunkeln."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), DIM_COLOR)
        painter.end()

