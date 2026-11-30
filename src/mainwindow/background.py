"""Hintergrundaufgaben für Funktionen mit Netzwerkzugriff (``BackgroundTask``)."""

from collections.abc import Callable
from typing import Any, override

from PyQt6 import QtCore, QtWidgets


class BackgroundSignals(QtCore.QObject):
    """Meldet Ergebnis (``finished``) oder Fehlertext (``failed``) zurück in den GUI-Thread."""

    finished = QtCore.pyqtSignal(object, object)
    failed = QtCore.pyqtSignal(object, str)


class BackgroundTask(QtCore.QRunnable):
    """
    Führt ``work`` im Thread-Pool aus (z. B. Kursabfragen), ohne die Oberfläche zu blockieren.

    ``on_finished`` bekommt das Ergebnis, ``button`` ist bis dahin gesperrt.
    """

    def __init__(
        self,
        work: Callable[[], Any],
        on_finished: Callable[[Any], None],
        button: QtWidgets.QAbstractButton | None,
    ) -> None:
        """Hintergrundauftrag mit Arbeit, Rückruf und zu sperrender Taste anlegen."""
        super().__init__()
        self.work = work
        self.on_finished = on_finished
        self.button = button
        self.signals = BackgroundSignals()
        self.setAutoDelete(False)

    @override
    def run(self) -> None:
        """Arbeit im Hintergrund ausführen und Ergebnis oder Fehler melden."""
        try:
            result = self.work()
        except Exception as error:
            self.signals.failed.emit(self, str(error))
        else:
            self.signals.finished.emit(self, result)

