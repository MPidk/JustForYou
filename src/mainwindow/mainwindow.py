from pathlib import Path
from PyQt6 import QtWidgets, uic, QtCore
import sys
from sqlcipher3 import dbapi2 as sqlite

from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import QPalette, QColor, QFont, QAction, QActionGroup
from config import PALETTE_DARK, PALETTE_LIGHT, CHECK_IF_UNSAVED, INIT_DB_PASSWORD

from grundrechner.mod_basiccalc import BasicCalculator

def make_palette(colors):
    p = QPalette()
    for role, c in colors.items():
        p.setColor(role, QColor(c))
    return p


BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "mainwindow.ui"


class Mainwindow(QtWidgets.QMainWindow):
    def __init__(self, connection):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.connection = connection
        self.showMaximized()
        self.refreshList()

        self.calc_count = 1
        self.is_saved = None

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

    @pyqtSlot()
    def on_np_0_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "0"))

    @pyqtSlot()
    def on_np_1_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "1"))

    @pyqtSlot()
    def on_np_2_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "2"))

    @pyqtSlot()
    def on_np_3_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "3"))

    @pyqtSlot()
    def on_np_4_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "4"))

    @pyqtSlot()
    def on_np_5_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "5"))

    @pyqtSlot()
    def on_np_6_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "6"))

    @pyqtSlot()
    def on_np_7_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "7"))

    @pyqtSlot()
    def on_np_8_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "8"))

    @pyqtSlot()
    def on_np_9_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "9"))

    @pyqtSlot()
    def on_np_comma_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + ","))

    @pyqtSlot()
    def on_np_plus_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "+"))

    @pyqtSlot()
    def on_np_minus_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "-"))

    @pyqtSlot()
    def on_np_multi_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "*"))

    @pyqtSlot()
    def on_np_divide_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "/"))

    @pyqtSlot()
    def on_np_bracket_open_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "("))

    @pyqtSlot()
    def on_np_bracket_close_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + ")"))

    @pyqtSlot()
    def on_np_ans_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "Ans"))

    @pyqtSlot()
    def on_np_clear_clicked(self):
        self.te_eingabe.clear()

    @pyqtSlot()
    def on_np_minus_bracket_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "(-)"))

    @pyqtSlot()
    def on_np_back_clicked(self):
        self.te_eingabe.setText(str(self.te_eingabe.toPlainText())[:-1])

    @pyqtSlot()
    def on_np_inherit_clicked(self):
        pass

    @pyqtSlot()
    def on_np_exec_clicked(self):
        result = self.te_eingabe.toPlainText()
        self.te_eingabe.append("= " + self.te_eingabe.toPlainText())

    @pyqtSlot()
    def on_np_fraction_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "[/]"))

    class TableModel(QtCore.QAbstractTableModel):

        def __init__(self, data, headers=None):
            super().__init__()
            self._data = data
            self._headers = headers or []

        def data(self, index, role):
            if role == QtCore.Qt.ItemDataRole.DisplayRole:
                value = self._data[index.row()][index.column()]
                return str(value)

        def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):
            if role != QtCore.Qt.ItemDataRole.DisplayRole:
                return None
            if orientation == QtCore.Qt.Orientation.Horizontal:
                if section < len(self._headers):
                    return self._headers[section]
            return None

        def rowCount(self, index):
            return len(self._data)

        def columnCount(self, index=QtCore.QModelIndex()):
            if self._data:
                return len(self._data[0])
            return len(self._headers)

        def insertRows(self, position, rows, parent=QtCore.QModelIndex()):
            self.beginInsertRows(parent, position, position + rows - 1)
            for i in range(rows):
                default_row = [""] * self.columnCount(None)
                self._data.insert(position, default_row)
            self.endInsertRows()
            self.layoutChanged.emit()
            return True

        def removeRows(self, position, rows, parent=QtCore.QModelIndex()):
            self.beginRemoveRows(parent, position, position + rows - 1)
            for i in range(rows):
                del self._data[position]
            self.endRemoveRows()
            self.layoutChanged.emit()
            return True

    def refreshList(self):
        cur = self.connection.cursor()

        cur.execute(
            "SELECT c.calculation, c.result, c.created_on, b.branch "
            "FROM CALCULATIONS c JOIN REF_BRANCHES b ON c.branch_id = b.id;"
        )
        rows = cur.fetchall()
        headers = ["Berechnung", "Ergebnis", "Erstellt am", "Branch"]
        table = self.TableModel(rows, headers)
        self.tv_log.setModel(table)


########### DESIGN-ANPASSUNG ##############
    def _strip_fixed_styles(self):
        # feste Hintergrundfarben der Buttons entfernen, damit Themes greifen
        for b in self.findChildren(type(self.np_0)):
            if b is not self.np_exec:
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

    def closeEvent(self, event):
        if CHECK_IF_UNSAVED == False or self.is_saved:
            self._close_db()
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
                self._close_db()
                event.accept()
            else:
                event.ignore()
        elif result == QtWidgets.QMessageBox.StandardButton.Discard:
            self._close_db()
            event.accept()
        else:
            event.ignore()

    def _close_db(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = Mainwindow()
    start.show()
    sys.exit(app.exec())