"""
Konfigurator für unseren Kunden: stellt den Installer für einen Endkunden zusammen.

Unser Kunde wählt 1 bis 3 Branchenmodule, 1 bis 4 Farbschemata und das
Passwort der Ergebnisliste. „Installer erstellen“ baut daraus mit NSIS einen
Installer, der nur die gewählten Module enthält (``konfigurator.build``). Das
Bauen läuft im Hintergrund mit Fortschrittsbalken, die Oberfläche bleibt
bedienbar. Als .exe bringt der Konfigurator Basis, Modulpool und NSIS selbst
mit; dann sind die Felder für Build-Ordner und NSIS ausgeblendet.
"""

import sys
from pathlib import Path

from PyQt6 import QtCore, QtWidgets, uic

from auslieferung.delivery import (
    Delivery,
    DeliveryError,
    checked_modules,
    checked_schemes,
    hash_password,
)
from auslieferung.schemes import DARK, MAX_SCHEMES, SCHEMES
from db_encryption.history_lock import password_problem
from eingabemodul.widgets import set_state
from konfigurator.build import (
    DEFAULT_OUTPUT,
    ModuleChoice,
    build_installer,
    default_dist,
    default_makensis,
    is_bundled,
    pool_modules,
)
from mainwindow import theme
from mainwindow.appearance_dialog import Appearance, scheme_icon
from mainwindow.background import BackgroundTask
from modulregister.build_config import MAX_BRANCH_MODULES

UI_FILE = Path(__file__).resolve().parent / "ui" / "configurator.ui"
WINDOW_FONT_SIZE = 10
SCHEME_COLUMNS = 2
BUILDING = "Installer wird erstellt … Das kann eine Minute dauern."
NO_MODULES = "Im Build-Ordner liegen keine Branchenmodule (dist\\branchenmodule)."
PROGRESS_STYLE = (
    "QProgressBar {{ background: #000000; color: #FFFFFF; border: 2px solid #333333;"
    " border-radius: 12px; text-align: center; font-weight: 600; }}\n"
    "QProgressBar::chunk {{ background: {accent}; border-radius: 10px; }}"
)


class ProgressSignals(QtCore.QObject):
    """Fortschritt aus dem Hintergrund-Thread in die Oberfläche (Prozent, Text)."""

    changed = QtCore.pyqtSignal(int, str)


class ConfiguratorWindow(QtWidgets.QMainWindow):
    """
    Fenster des Konfigurators (Aufbau aus ``ui/configurator.ui``).

    Modul- und Schema-Auswahl entstehen als Kontrollkästchen im Code. Ist die
    Höchstzahl erreicht, sind die übrigen Kästchen gesperrt. Die Reihenfolge
    der Schemata ist die Reihenfolge des Anklickens; das erste ist beim
    Endkunden das Start-Schema.
    """

    lay_modules: QtWidgets.QVBoxLayout
    lay_schemes: QtWidgets.QGridLayout
    le_password: QtWidgets.QLineEdit
    le_password_confirm: QtWidgets.QLineEdit
    le_output: QtWidgets.QLineEdit
    le_dist: QtWidgets.QLineEdit
    le_makensis: QtWidgets.QLineEdit
    btn_output: QtWidgets.QPushButton
    btn_dist: QtWidgets.QPushButton
    btn_makensis: QtWidgets.QPushButton
    lbl_status: QtWidgets.QLabel
    pgb_build: QtWidgets.QProgressBar
    btn_build: QtWidgets.QPushButton
    lbl_dist: QtWidgets.QLabel
    lbl_makensis: QtWidgets.QLabel

    def __init__(self, dist: Path | None = None, makensis: Path | None = None) -> None:
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.setProperty("theme", DARK)
        self.setStyleSheet(
            theme.stylesheet(Appearance(self.font().family(), WINDOW_FONT_SIZE), SCHEMES[0], DARK)
        )
        self.module_boxes: dict[str, QtWidgets.QCheckBox] = {}
        self.scheme_boxes: dict[str, QtWidgets.QCheckBox] = {}
        self.scheme_order: list[str] = []
        self.task: BackgroundTask | None = None
        self.progress = ProgressSignals(self)
        self.progress.changed.connect(self.show_progress)
        self.pgb_build.setStyleSheet(PROGRESS_STYLE.format(accent=SCHEMES[0].dark_accent))
        self.pgb_build.hide()
        found = makensis if makensis is not None else default_makensis()
        self.le_dist.setText(str(dist or default_dist()))
        self.le_makensis.setText(str(found) if found else "")
        desktop = QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.StandardLocation.DesktopLocation
        )
        self.le_output.setText(str(Path(desktop or Path.home()) / DEFAULT_OUTPUT))
        self._build_schemes()
        self.load_modules()
        self.le_dist.editingFinished.connect(self.load_modules)
        self.btn_dist.clicked.connect(self.choose_dist)
        self.btn_output.clicked.connect(self.choose_output)
        self.btn_makensis.clicked.connect(self.choose_makensis)
        self.btn_build.clicked.connect(self.start_build)
        if dist is None and is_bundled():
            for widget in (self.lbl_dist, self.le_dist, self.btn_dist):
                widget.hide()
            for widget in (self.lbl_makensis, self.le_makensis, self.btn_makensis):
                widget.hide()

    def _build_schemes(self) -> None:
        """Ein Kästchen mit Farbfeld je Schema, in zwei Spalten."""
        for index, scheme in enumerate(SCHEMES):
            box = QtWidgets.QCheckBox(scheme.title)
            box.setObjectName(f"cb_scheme_{scheme.key}")
            box.setIcon(scheme_icon(scheme, DARK))
            box.toggled.connect(lambda on, key=scheme.key: self._scheme_toggled(key, on))
            self.scheme_boxes[scheme.key] = box
            self.lay_schemes.addWidget(box, index // SCHEME_COLUMNS, index % SCHEME_COLUMNS)
        self.lay_schemes.setRowStretch(len(SCHEMES) // SCHEME_COLUMNS + 1, 1)

    def load_modules(self) -> None:
        """Modulauswahl aus dem Modulpool im Build-Ordner (neu) aufbauen."""
        for box in self.module_boxes.values():
            self.lay_modules.removeWidget(box)
            box.deleteLater()
        self.module_boxes.clear()
        choices: tuple[ModuleChoice, ...] = pool_modules(Path(self.le_dist.text()))
        for choice in choices:
            box = QtWidgets.QCheckBox(choice.title)
            box.setObjectName(f"cb_module_{choice.key}")
            box.setToolTip(choice.key)
            box.toggled.connect(self._limit_modules)
            self.module_boxes[choice.key] = box
            self.lay_modules.insertWidget(self.lay_modules.count(), box)
            box.show()
        if not choices:
            self.show_status(NO_MODULES, "error")
        self._limit_modules()

    def _limit_modules(self) -> None:
        self._limit(self.module_boxes, MAX_BRANCH_MODULES)

    def _scheme_toggled(self, key: str, on: bool) -> None:
        if on and key not in self.scheme_order:
            self.scheme_order.append(key)
        if not on and key in self.scheme_order:
            self.scheme_order.remove(key)
        self._limit(self.scheme_boxes, MAX_SCHEMES)

    @staticmethod
    def _limit(boxes: dict[str, QtWidgets.QCheckBox], limit: int) -> None:
        full = sum(box.isChecked() for box in boxes.values()) >= limit
        for box in boxes.values():
            box.setEnabled(box.isChecked() or not full)

    def chosen_modules(self) -> tuple[str, ...]:
        """Gewählte Module in der Reihenfolge des Modulpools."""
        return tuple(key for key, box in self.module_boxes.items() if box.isChecked())

    def chosen_schemes(self) -> tuple[str, ...]:
        """Gewählte Farbschemata in der Reihenfolge des Anklickens."""
        return tuple(self.scheme_order)

    def problem(self) -> str | None:
        """Was dem Bauen noch im Weg steht, oder None."""
        try:
            checked_modules(self.chosen_modules())
            checked_schemes(self.chosen_schemes())
        except DeliveryError as error:
            return str(error)
        password = password_problem(self.le_password.text(), self.le_password_confirm.text())
        if password is not None:
            return password
        if not self.le_output.text().strip().lower().endswith(".exe"):
            return "Der Installer muss als .exe gespeichert werden."
        return None

    def delivery(self) -> Delivery:
        """Lieferung aus der Auswahl; das Passwort nur als Hash."""
        return Delivery(
            self.chosen_modules(), self.chosen_schemes(), hash_password(self.le_password.text())
        )

    def start_build(self) -> bool:
        """Prüfen und den Installer im Hintergrund bauen; False bei einem Eingabefehler."""
        problem = self.problem()
        if problem is not None:
            self.show_status(problem, "error")
            return False
        delivery = self.delivery()
        dist = Path(self.le_dist.text())
        output = Path(self.le_output.text().strip())
        makensis = Path(self.le_makensis.text()) if self.le_makensis.text().strip() else None
        self.le_password.clear()
        self.le_password_confirm.clear()
        self.show_status(BUILDING, "")
        self.pgb_build.setValue(0)
        self.pgb_build.show()
        report = self.progress.changed.emit
        self.task = BackgroundTask(
            lambda: build_installer(dist, delivery, output, makensis, report),
            self._built,
            self.btn_build,
        )
        self.task.signals.finished.connect(lambda _task, result: self._built(result))
        self.task.signals.failed.connect(lambda _task, message: self._failed(message))
        self.btn_build.setEnabled(False)
        QtCore.QThreadPool.globalInstance().start(self.task)
        return True

    def show_progress(self, percent: int, text: str) -> None:
        """Fortschritt des Bauens im Balken und in der Statuszeile."""
        self.pgb_build.setValue(max(self.pgb_build.value(), percent))
        self.show_status(text, "")

    def _built(self, output: Path) -> None:
        self.btn_build.setEnabled(True)
        self.task = None
        self.pgb_build.setValue(100)
        self.show_status(f"Installer erstellt: {output}", "ok")

    def _failed(self, message: str) -> None:
        self.btn_build.setEnabled(True)
        self.task = None
        self.pgb_build.hide()
        self.show_status(f"Der Installer konnte nicht erstellt werden. {message}", "error")

    def show_status(self, text: str, state: str) -> None:
        """Statuszeile unter den Eingaben (``state``: "", "ok" oder "error")."""
        self.lbl_status.setText(text)
        set_state(self.lbl_status, state)

    def choose_dist(self) -> None:
        """Build-Ordner (``dist`` aus ``justforyou.spec``) wählen."""
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Build-Ordner wählen", self.le_dist.text()
        )
        if folder:
            self.le_dist.setText(folder)
            self.load_modules()

    def choose_output(self) -> None:
        """Speicherort des Installers wählen."""
        path, _filter = QtWidgets.QFileDialog.getSaveFileName(
            self, "Installer speichern", self.le_output.text(), "Programm (*.exe)"
        )
        if path:
            self.le_output.setText(path)

    def choose_makensis(self) -> None:
        """``makensis.exe`` wählen."""
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(
            self, "makensis.exe wählen", self.le_makensis.text(), "Programm (makensis.exe)"
        )
        if path:
            self.le_makensis.setText(path)


def main() -> None:
    """Konfigurator starten."""
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle(QtWidgets.QStyleFactory.create("Fusion"))
    theme.load_fonts()
    window = ConfiguratorWindow()
    window.show()
    sys.exit(app.exec())
