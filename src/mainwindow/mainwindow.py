import sys
from pathlib import Path
from typing import override

from config import CHECK_IF_UNSAVED, PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QAction, QActionGroup, QColor, QFont, QPalette


def make_palette(colors):
    p = QPalette()
    for role, c in colors.items():
        p.setColor(role, QColor(c))
    return p


# Ordner dieser Datei (src/mainwindow/)
BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "mainwindow.ui"   # an tatsächlichen Ort anpassen!


class Mainwindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)   # statt uic.loadUiType(...)
        self.showMaximized()

        self.calc_count = 153
        self.is_saved = True   # True = keine ungespeicherten Änderungen

        self.status_bar = self.statusBar()
        self.status_calc_count = QtWidgets.QLabel(
            "gespeicherte Berechnungen: " + str(self.calc_count)
        )
        self.status_bar.addPermanentWidget(self.status_calc_count)
        self.settings = QSettings("JustForYou", "Rechner")
        self.base_size = 10
        self._strip_fixed_styles()
        self._build_view_menu()
        self.apply_theme(self.settings.value("theme", "Hell"))
        self.apply_scale(int(self.settings.value("scale", 100)))

    def _strip_fixed_styles(self):
        # feste Hintergrundfarben der Buttons entfernen, damit Themes greifen
        for b in self.findChildren(type(self.np_0)):
            if b is not self.np_exec:  # "=" bleibt Akzentfarbe
                b.setStyleSheet("")
            b.setMinimumSize(24, 24)

    def _build_view_menu(self):
        menu = self.menubar.addMenu("Ansicht")
        theme_menu = menu.addMenu("Design")
        group = QActionGroup(self)
        for name in ("Hell", "Dunkel", "System"):
            a = QAction(name, self, checkable=True)
            a.triggered.connect(lambda _, n=name: self.apply_theme(n))
            group.addAction(a)
            theme_menu.addAction(a)

        scale_menu = menu.addMenu("Größe")
        for pct in (75, 100, 125, 150, 200):
            a = QAction(f"{pct} %", self)
            a.triggered.connect(lambda _, p=pct: self.apply_scale(p))
            scale_menu.addAction(a)
        scale_menu.addSeparator()
        custom = QAction("Benutzerdefiniert …", self)
        custom.triggered.connect(self.custom_scale)
        scale_menu.addAction(custom)

    def apply_theme(self, name):
        app = QtWidgets.QApplication.instance()
        app.setStyle(QtWidgets.QStyleFactory.create("Fusion"))
        if name == "Hell":
            app.setPalette(make_palette(PALETTE_LIGHT))
        elif name == "Dunkel":
            app.setPalette(make_palette(PALETTE_DARK))
        else:
            app.setPalette(app.style().standardPalette())
        self.settings.setValue("theme", name)

    def apply_scale(self, percent):
        percent = max(50, min(300, percent))
        f = QFont(QtWidgets.QApplication.instance().font())
        f.setPointSizeF(self.base_size * percent / 100)
        QtWidgets.QApplication.instance().setFont(f)
        # Mindestgrößen der Buttons mitskalieren
        side = int(24 * percent / 100)
        for b in self.calculatorPanel_2.findChildren(QtWidgets.QPushButton):
            b.setMinimumSize(side, side)
        self.settings.setValue("scale", percent)

    def custom_scale(self):
        v, ok = QtWidgets.QInputDialog.getInt(self, "Größe", "Skalierung in %:",
                                              int(self.settings.value("scale", 100)), 50, 300, 5)
        if ok:
            self.apply_scale(v)

    def save(self) -> bool:
        """Speicherlogik. Gibt True zurück, wenn erfolgreich gespeichert wurde."""
        try:
            # TODO: hier wirklich speichern
            self.is_saved = True
            return True
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Fehler", f"Speichern fehlgeschlagen:\n{e}")
            return False

    @override
    def closeEvent(self, event):
        if not CHECK_IF_UNSAVED or self.is_saved:
            event.accept()
            return

        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
        box.setWindowTitle("Ungespeicherte Berechnungen")
        box.setText("Es gibt ungespeicherte Berechnungen. Möchten Sie diese speichern?")
        box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Save
            | QtWidgets.QMessageBox.StandardButton.Discard
            | QtWidgets.QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.Save)
        result = box.exec()

        if result == QtWidgets.QMessageBox.StandardButton.Save:
            if self.save():
                event.accept()
            else:
                event.ignore()      # Speichern fehlgeschlagen -> offen lassen
        elif result == QtWidgets.QMessageBox.StandardButton.Discard:
            event.accept()
        else:
            event.ignore()          # Abbrechen -> Fenster bleibt offen


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = Mainwindow()
    start.show()
    sys.exit(app.exec())
