import os
import sys
from pathlib import Path
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import pyqtSlot
from sqlcipher3 import dbapi2 as sqlite

from config import MAX_DECRYPT_TRYS, NOTIFY_MAX_DECRYPT_TRY

BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "decrypt_message.ui"

# Passe den Dateinamen ggf. auf database_encr.db an, falls das bei dir die verschlüsselte DB ist.
DB_PATH = BASE_DIR.parents[1] /  "src" / "database" / "database_encr.db"


class DecryptMessage(QtWidgets.QDialog):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)

        self.pw_trys = 0
        self.pb_decrypt.setValue(0)
        self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

        self.connection = None
        self.password = None

        # Wichtig: Signale selbst verbinden (keine Auto-accept/reject Verbindung im .ui)
        self.bb_decrypt.accepted.connect(self.try_decrypt)
        self.bb_decrypt.rejected.connect(self.reject)

    def _try_open_database(self, password: str):
        if not DB_PATH.exists():
            QtWidgets.QMessageBox.critical(self, "Fehler", f"DB nicht gefunden:\n{DB_PATH}")
            return None

        def open_with_pragmas(pragmas):
            conn = sqlite.connect(str(DB_PATH))
            cur = conn.cursor()
            for p in pragmas:
                cur.execute(p)

            # Validierung: muss existieren (nicht nur "irgendeine DB geöffnet")
            cur.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='CALCULATIONS';"
            )
            row = cur.fetchone()
            if not row:
                raise sqlite.DatabaseError("Tabelle CALCULATIONS fehlt")
            return conn

        safe_pw = password.replace("'", "''")

        candidates = [
            # SQLCipher 4
            [f"PRAGMA key = '{safe_pw}';"],
            # SQLCipher 3 Kompatibilität
            [f"PRAGMA key = '{safe_pw}';", "PRAGMA cipher_compatibility = 3;"],
            # Häufige Legacy-Parameter
            [
                f"PRAGMA key = '{safe_pw}';",
                "PRAGMA cipher_page_size = 1024;",
                "PRAGMA kdf_iter = 64000;",
                "PRAGMA cipher_hmac_algorithm = HMAC_SHA1;",
                "PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1;",
            ],
        ]

        for pragmas in candidates:
            conn = None
            try:
                conn = open_with_pragmas(pragmas)
                return conn
            except Exception as e:
                print("Decrypt-Versuch fehlgeschlagen:", pragmas, "->", e)
                if conn is not None:
                    conn.close()

        return None

    def try_decrypt(self):
        pw = self.le_password.text()  # kein strip(), falls Leerzeichen Teil des Passworts sind
        if not pw:
            QtWidgets.QMessageBox.warning(self, "Fehler", "Bitte Passwort eingeben.")
            return

        self.pb_decrypt.setValue(50)
        QtWidgets.QApplication.processEvents()

        conn = self._try_open_database(pw)
        if conn is None:
            self.pw_trys = self.pw_trys + 1
            if self.pw_trys == NOTIFY_MAX_DECRYPT_TRY:
                self.pb_decrypt.setValue(0)
                QtWidgets.QMessageBox.critical(
                    self, "Fehler", "Passwort falsch.\nACHTUNG : Bei der nächsten falschen Eingabe wird die Datenbank gelöscht."
                )
                return
            if self.pw_trys >= MAX_DECRYPT_TRYS:
                os.remove(str(DB_PATH))
                self.pb_decrypt.setValue(100)
                QtWidgets.QMessageBox.critical(
                    self, "Fehler", "Sie haben das Passwort zu oft falsch eingegeben. \nDie Datenbank wurde gelöscht."
                )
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
