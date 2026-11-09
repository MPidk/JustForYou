from pathlib import Path
from PyQt6 import QtWidgets, uic, QtCore
import sys

from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import QPalette, QColor, QFont, QAction, QActionGroup

from branchenmodule.mod_grades import GradeCalculator
from branchenmodule.mod_mathfunctions import MathFunctions
from config import PALETTE_DARK, PALETTE_LIGHT, CHECK_IF_UNSAVED
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import ValidationError, CalculationError
from db_encryption.change_password import ChangePassword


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

        self.is_saved = None
        self.last_result = None
        self.just_calculated = False

        self.status_bar = self.statusBar()
        self.status_calc_count = QtWidgets.QLabel(
            "gespeicherte Berechnungen: " + str(self.get_calculation_count())
        )
        self.status_bar.addPermanentWidget(self.status_calc_count)
        self.settings = QSettings("JustForYou", "Rechner")
        self.base_size = 10
        self._strip_fixed_styles()
        self._build_view_menu()
        self._build_settings_menu()
        self.apply_theme(self.settings.value("theme", "Hell"))
        self.apply_scale(int(self.settings.value("scale", 100)))

        self.te_eingabe.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            obj is self.te_eingabe
            and event.type() == QtCore.QEvent.Type.KeyPress
            and self.just_calculated
        ):
            text = event.text()
            # Nur druckbare Zeichen betrachten, keine Navigation/Strg-Kombinationen
            if text and text.isprintable():
                self.just_calculated = False
                if text in "+-*/^×" and self.last_result is not None:
                    self.te_eingabe.setText("Ans" + text)
                else:
                    self.te_eingabe.setText(text)
                cursor = self.te_eingabe.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                self.te_eingabe.setTextCursor(cursor)
                return True  # Event wurde verarbeitet
        return super().eventFilter(obj, event)

#######     NUMPAD    ##########
    @pyqtSlot()
    def on_np_0_clicked(self): self._insert("0")
    @pyqtSlot()
    def on_np_1_clicked(self): self._insert("1")
    @pyqtSlot()
    def on_np_2_clicked(self): self._insert("2")
    @pyqtSlot()
    def on_np_3_clicked(self): self._insert("3")
    @pyqtSlot()
    def on_np_4_clicked(self): self._insert("4")
    @pyqtSlot()
    def on_np_5_clicked(self): self._insert("5")
    @pyqtSlot()
    def on_np_6_clicked(self): self._insert("6")
    @pyqtSlot()
    def on_np_7_clicked(self): self._insert("7")
    @pyqtSlot()
    def on_np_8_clicked(self): self._insert("8")
    @pyqtSlot()
    def on_np_9_clicked(self): self._insert("9")

    @pyqtSlot()
    def on_np_comma_clicked(self): self._insert(",")
    @pyqtSlot()
    def on_np_plus_clicked(self): self._insert("+", True)
    @pyqtSlot()
    def on_np_minus_clicked(self): self._insert("-", True)
    @pyqtSlot()
    def on_np_multi_clicked(self): self._insert("*", True)
    @pyqtSlot()
    def on_np_divide_clicked(self): self._insert("/", True)
    @pyqtSlot()
    def on_np_bracket_open_clicked(self): self._insert("(")
    @pyqtSlot()
    def on_np_bracket_close_clicked(self): self._insert(")")
    @pyqtSlot()
    def on_np_ans_clicked(self): self._insert("Ans")
    @pyqtSlot()
    def on_np_minus_bracket_clicked(self): self._insert("(-)")
    @pyqtSlot()
    def on_btn_potence_clicked(self): self._insert("^")
    @pyqtSlot()
    def on_btn_sqroot_clicked(self): self._insert("√")
    @pyqtSlot()
    def on_btn_faculty_clicked(self): self._insert("!")
    @pyqtSlot()
    def on_btn_dec_frac_clicked(self): pass

    @pyqtSlot()
    def on_np_clear_clicked(self):
        self.just_calculated = False
        self.te_eingabe.clear()

    @pyqtSlot()
    def on_np_back_clicked(self):
        self.just_calculated = False
        self.te_eingabe.setText(self.te_eingabe.toPlainText()[:-1])

    @pyqtSlot()
    def on_np_inherit_clicked(self):
        pass

    @pyqtSlot()
    def on_np_exec_clicked(self):
        text = self.te_eingabe.toPlainText().strip()
        if not text:
            return

        # Nur die letzte Zeile berechnen
        expression = text.splitlines()[-1].strip()

        # Ans ersetzen (in Klammern, damit negative Werte korrekt bleiben)
        if "Ans" in expression:
            if self.last_result is None:
                QtWidgets.QMessageBox.warning(
                    self, "Hinweis", "Es gibt noch kein vorheriges Ergebnis (Ans)."
                )
                return
            expression_calc = expression.replace("Ans", f"({self.last_result})")
        else:
            expression_calc = expression

        # Klammer-Minus-Taste "(-)" -> "-"
        expression_calc = expression_calc.replace("(-)", "-")

        rechner = BasicCalculator()
        try:
            result = rechner.calculate(expression_calc)
        except (ValidationError, CalculationError) as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        self.te_eingabe.append("= " + str(result.value))
        self.last_result = result.value
        self.just_calculated = True

        self._save_calculation(expression, result.value, 1)

    @pyqtSlot()
    def on_np_fraction_clicked(self):
        self.te_eingabe.setText((self.te_eingabe.toPlainText() + "[/]"))

    @pyqtSlot()
    def on_btn_dec_frac_clicked(self):
        if self.last_result is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch kein Ergebnis zum Umwandeln."
            )
            return

        rechner = MathFunctions()

        try:
            # Wenn aktuell ein Dezimalwert vorliegt -> Bruch
            result = rechner.decimal_to_fraction(self.last_result)
        except ValidationError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        self.te_eingabe.setText(str(result.expression))
        self.last_result = result.value
        self.just_calculated = True


######### Notenberechnung #########
    @pyqtSlot()
    def on_btn_grades_clicked(self):
        calculator = GradeCalculator()
        expression = self.te_grades.toPlainText()
        calculator.read_grades_from_string(expression)
        result = calculator.get_average()
        self.sb_grades_count.setValue(calculator.get_count())
        self.dsb_grades_avg.setValue(result)
        self._save_calculation(expression, result, 3)


    def _save_calculation(self, expression: str, value: str, branch_id : int):
        try:
            cur = self.connection.cursor()
            cur.execute(
                "INSERT INTO CALCULATIONS (calculation, result, branch_id) "
                "VALUES (?, ?, ?);",
                (expression, value, branch_id),
            )
            self.connection.commit()
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Speichern in der Datenbank fehlgeschlagen:\n{e}"
            )
            return

        self.refreshList()
        self.is_saved = True

    def _insert(self, text: str, is_operator: bool = False):
        """
        Hängt Text an die Eingabe an.
        Nach einer Berechnung beginnt eine neue Rechnung:
        - Operator (+ - * / ^ ...): mit Ans starten, z. B. "Ans+5"
        - Zahl/Klammer/Funktion: alles löschen und neu beginnen
        """
        if self.just_calculated:
            self.just_calculated = False
            if is_operator and self.last_result is not None:
                self.te_eingabe.setText("Ans" + text)
            else:
                self.te_eingabe.setText(text)
        else:
            self.te_eingabe.setText(self.te_eingabe.toPlainText() + text)

        # Cursor ans Ende setzen
        cursor = self.te_eingabe.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.te_eingabe.setTextCursor(cursor)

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
            "FROM CALCULATIONS c JOIN REF_BRANCHES b ON c.branch_id = b.id order by c.id desc;"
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

    def _build_settings_menu(self):
        menu = self.menubar.addMenu("Einstellungen")
        action = QAction("Passwort ändern …", self)
        action.triggered.connect(self.change_password)
        menu.addAction(action)

    @pyqtSlot()
    def change_password(self):
        dialog = ChangePassword(self.connection, self)
        dialog.exec()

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

    def get_calculation_count(self) -> int:
        cur = self.connection.cursor()
        cur.execute("SELECT COUNT(*) FROM CALCULATIONS;")
        return cur.fetchone()[0]


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = Mainwindow()
    start.show()
    sys.exit(app.exec())