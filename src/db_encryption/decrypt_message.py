import sys
from pathlib import Path

from config import MAX_DECRYPT_TRYS, NOTIFY_MAX_DECRYPT_TRY
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import pyqtSlot
from sqlcipher3 import dbapi2 as sqlite

from database.storage import database_path, open_database

BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "decrypt_message.ui"


class DecryptMessage(QtWidgets.QDialog):
    def __init__(self, path: Path | None = None):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.setWindowTitle("Ergebnisliste entsperren")

        self.db_path = path or database_path()
        self.pw_trys = 0
        self.pb_decrypt.setValue(0)
        self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

        self.connection = None
        self.password: str | None = None

        self.bb_decrypt.accepted.connect(self.try_decrypt)
        self.bb_decrypt.rejected.connect(self.reject)

    def _try_open_database(self, password: str):
        if not self.db_path.is_file():
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"DB nicht gefunden:\n{self.db_path}"
            )
            return None
        return open_database(self.db_path, password)

    def try_decrypt(self):
        pw = self.le_password.text()
        if not pw:
            QtWidgets.QMessageBox.warning(self, "Fehler", "Bitte Passwort eingeben.")
            return

        self.pb_decrypt.setValue(50)
        QtWidgets.QApplication.processEvents()

        try:
            conn = self._try_open_database(pw)
        except (sqlite.Error, OSError) as error:
            self.pb_decrypt.setValue(0)
            QtWidgets.QMessageBox.critical(
                self,
                "Fehler",
                "Die Ergebnisliste konnte nicht geöffnet werden "
                f"(kein Passwortfehler):\n{error}",
            )
            return
        if conn is None:
            self.pw_trys = self.pw_trys + 1
            if self.pw_trys == NOTIFY_MAX_DECRYPT_TRY:
                self.pb_decrypt.setValue(0)
                QtWidgets.QMessageBox.critical(
                    self,
                    "Fehler",
                    "Passwort falsch.\n"
                    "ACHTUNG : Bei der nächsten falschen Eingabe wird die Datenbank gelöscht.",
                )
                return
            if self.pw_trys >= MAX_DECRYPT_TRYS:
                self.db_path.unlink(missing_ok=True)
                self.pb_decrypt.setValue(100)
                QtWidgets.QMessageBox.critical(
                    self,
                    "Fehler",
                    "Sie haben das Passwort zu oft falsch eingegeben. \n"
                    "Die Datenbank wurde gelöscht.",
                )
                self.reject()
                return
            self.pb_decrypt.setValue(0)
            QtWidgets.QMessageBox.warning(
                self, "Fehler", "Passwort falsch"
            )
            self.le_password.clear()
            self.le_password.setFocus()
            return

        self.pb_decrypt.setValue(100)
        self.connection = conn
        self.password = pw
        self.accept()

    @pyqtSlot()
    def on_cb_show_clicked(self):
        if self.cb_show.isChecked():
            self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal)
        else:
            self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    dlg = DecryptMessage()
    dlg.show()
    sys.exit(app.exec())
