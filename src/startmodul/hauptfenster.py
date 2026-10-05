from functools import partial
from pathlib import Path
from typing import override

from PyQt6.QtGui import QAction, QActionGroup, QCloseEvent
from PyQt6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from grundrechner.grundrechner_widget import GrundrechnerWidget
from startmodul.darstellung import MAX_PROZENT, MIN_PROZENT, Darstellung, Design
from startmodul.historie_reiter import HistorieReiter
from startmodul.ui import HauptfensterVorlage

GROESSEN_PROZENT = (75, 100, 125, 150, 200)
GROESSEN_SCHRITT = 5
BRANCHEN_REITER = (
    "mathematische Berechnungen",
    "Prozentrechnung",
    "Finanzberechnungen",
    "Kreditberechnungen",
    "IT-Berechnungen",
    "Notenberechnung",
)

class Hauptfenster(QMainWindow, HauptfensterVorlage):
    def __init__(self, darstellung: Darstellung) -> None:
        super().__init__()
        self.setupUi(self)
        self._darstellung = darstellung
        self._gespeichert = True

        self.historie = HistorieReiter()
        self.reiter.addTab(self.historie, "Historie")
        for titel in BRANCHEN_REITER:
            self.reiter.addTab(QWidget(), titel)
        self.reiter.setCurrentIndex(0)

        self.grundrechner = GrundrechnerWidget()
        bereich = QVBoxLayout(self.grundrechnerBereich)
        bereich.setContentsMargins(0, 0, 0, 0)
        bereich.addWidget(self.grundrechner)

        self._anzahl_anzeige = QLabel()
        self.statusbar.addPermanentWidget(self._anzahl_anzeige)

        self.historie.geaendert.connect(self._historie_geaendert)
        self.action_speichern.triggered.connect(self.speichern)
        self.historie.btn_speichern.clicked.connect(self.speichern)
        self._ansicht_menue_erstellen()

        self._darstellung.design_anwenden(self._darstellung.design)
        self._darstellung.groesse_anwenden(self._darstellung.prozent, self)
        self._anzahl_aktualisieren()

    def _historie_geaendert(self) -> None:
        self._gespeichert = False
        self._anzahl_aktualisieren()

    def _anzahl_aktualisieren(self) -> None:
        self._anzahl_anzeige.setText(f"Berechnungen: {self.historie.anzahl()}")

    def _ansicht_menue_erstellen(self) -> None:
        ansicht = self.menubar.addMenu("Ansicht")

        design_menue = ansicht.addMenu("Design")
        gruppe = QActionGroup(self)
        for design in Design:
            aktion = QAction(design.value, self, checkable=True)
            aktion.setChecked(design is self._darstellung.design)
            aktion.triggered.connect(partial(self._darstellung.design_anwenden, design))
            gruppe.addAction(aktion)
            design_menue.addAction(aktion)

        groessen_menue = ansicht.addMenu("Größe")
        for prozent in GROESSEN_PROZENT:
            aktion = QAction(f"{prozent} %", self)
            aktion.triggered.connect(partial(self._darstellung.groesse_anwenden, prozent, self))
            groessen_menue.addAction(aktion)
        groessen_menue.addSeparator()
        benutzerdefiniert = QAction("Benutzerdefiniert …", self)
        benutzerdefiniert.triggered.connect(self._groesse_abfragen)
        groessen_menue.addAction(benutzerdefiniert)

    def _groesse_abfragen(self) -> None:
        prozent, bestaetigt = QInputDialog.getInt(
            self, "Größe", "Skalierung in %:",
            self._darstellung.prozent, MIN_PROZENT, MAX_PROZENT, GROESSEN_SCHRITT,
        )
        if bestaetigt:
            self._darstellung.groesse_anwenden(prozent, self)

    def speichern(self) -> bool:
        pfad, _ = QFileDialog.getSaveFileName(
            self, "Berechnungen speichern", "", "Textdateien (*.txt)"
        )
        if not pfad:
            return False
        try:
            Path(pfad).write_text("\n".join(self.historie.eintraege()), encoding="utf-8")
        except OSError as fehler:
            QMessageBox.critical(self, "Fehler", f"Speichern fehlgeschlagen:\n{fehler}")
            return False
        self._gespeichert = True
        return True

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        if self._gespeichert or self._schliessen_bestaetigt():
            event.accept()
        else:
            event.ignore()

    def _schliessen_bestaetigt(self) -> bool:
        antwort = QMessageBox.warning(
            self,
            "Ungespeicherte Berechnungen",
            "Es gibt ungespeicherte Berechnungen. Möchten Sie diese speichern?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if antwort == QMessageBox.StandardButton.Save:
            return self.speichern()
        return antwort == QMessageBox.StandardButton.Discard