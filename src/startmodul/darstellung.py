from enum import StrEnum

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QPushButton, QStyleFactory, QWidget


class Design(StrEnum):
    HELL = "Hell"
    DUNKEL = "Dunkel"
    SYSTEM = "System"


FARBEN: dict[Design, dict[QPalette.ColorRole, str]] = {
    Design.HELL: {
        QPalette.ColorRole.Window: "#F0F0F0", QPalette.ColorRole.WindowText: "#000000",
        QPalette.ColorRole.Base: "#FFFFFF", QPalette.ColorRole.Text: "#000000",
        QPalette.ColorRole.Button: "#F0F0F0", QPalette.ColorRole.ButtonText: "#000000",
    },
    Design.DUNKEL: {
        QPalette.ColorRole.Window: "#2B2B2B", QPalette.ColorRole.WindowText: "#EEEEEE",
        QPalette.ColorRole.Base: "#1E1E1E", QPalette.ColorRole.Text: "#EEEEEE",
        QPalette.ColorRole.Button: "#3C3F41", QPalette.ColorRole.ButtonText: "#EEEEEE",
    },
}

GRUNDSCHRIFTGROESSE = 10
TASTENGROESSE = 24
MIN_PROZENT = 50
MAX_PROZENT = 300
STANDARD_PROZENT = 100


def _palette(farben: dict[QPalette.ColorRole, str]) -> QPalette:
    palette = QPalette()
    for rolle, farbe in farben.items():
        palette.setColor(rolle, QColor(farbe))
    return palette


class Darstellung:
    def __init__(self, app: QApplication) -> None:
        self._app = app
        self._einstellungen = QSettings("JustForYou", "Rechner")

    @property
    def design(self) -> Design:
        return Design(self._einstellungen.value("design", Design.HELL))

    @property
    def prozent(self) -> int:
        return int(self._einstellungen.value("prozent", STANDARD_PROZENT))

    def design_anwenden(self, design: Design) -> None:
        self._app.setStyle(QStyleFactory.create("Fusion"))
        if design is Design.SYSTEM:
            self._app.setPalette(self._app.style().standardPalette())
        else:
            self._app.setPalette(_palette(FARBEN[design]))
        self._einstellungen.setValue("design", design.value)

    def groesse_anwenden(self, prozent: int, fenster: QWidget) -> None:
        prozent = max(MIN_PROZENT, min(MAX_PROZENT, prozent))
        schrift = QFont(self._app.font())
        schrift.setPointSizeF(GRUNDSCHRIFTGROESSE * prozent / 100)
        self._app.setFont(schrift)
        seite = TASTENGROESSE * prozent // 100
        for taste in fenster.findChildren(QPushButton):
            taste.setMinimumSize(seite, seite)
        self._einstellungen.setValue("prozent", prozent)