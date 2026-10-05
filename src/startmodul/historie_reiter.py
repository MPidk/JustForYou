from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from startmodul.ui import HistorieVorlage

class HistorieReiter(QWidget, HistorieVorlage):
    geaendert = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setupUi(self)
        self.btn_loeschen.clicked.connect(self.leeren)

    def hinzufuegen(self, eintrag: str) -> None:
        self.liste.addItem(eintrag)
        self.liste.scrollToBottom()
        self.geaendert.emit()

    def leeren(self) -> None:
        self.liste.clear()
        self.geaendert.emit()

    def eintraege(self) -> list[str]:
        return [self.liste.item(zeile).text() for zeile in range(self.liste.count())]

    def anzahl(self) -> int:
        return self.liste.count()