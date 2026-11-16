from PyQt6 import QtWidgets
from sqlcipher3 import dbapi2 as sqlite

from database import storage
from db_encryption.setup_password import password_problem


class ChangePassword(QtWidgets.QDialog):
    def __init__(self, connection, parent=None):
        super().__init__(parent)
        self.connection = connection
        self.setWindowTitle("Passwort ändern")
        self.setModal(True)

        self.le_password = QtWidgets.QLineEdit()
        self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

        self.le_password_confirm = QtWidgets.QLineEdit()
        self.le_password_confirm.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

        self.cb_show = QtWidgets.QCheckBox("Passwort anzeigen")
        self.cb_show.toggled.connect(self._toggle_password_visibility)

        form = QtWidgets.QFormLayout()
        form.addRow("Neues Passwort:", self.le_password)
        form.addRow("Passwort bestätigen:", self.le_password_confirm)

        self.pb_progress = QtWidgets.QProgressBar()
        self.pb_progress.setRange(0, 100)
        self.pb_progress.setValue(0)
        self.pb_progress.setTextVisible(False)

        self.bb_buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        self.bb_buttons.accepted.connect(self.change_password)
        self.bb_buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.cb_show)
        layout.addWidget(self.pb_progress)
        layout.addWidget(self.bb_buttons)

    def _toggle_password_visibility(self, visible: bool):
        mode = (
            QtWidgets.QLineEdit.EchoMode.Normal
            if visible
            else QtWidgets.QLineEdit.EchoMode.Password
        )
        self.le_password.setEchoMode(mode)
        self.le_password_confirm.setEchoMode(mode)

    def change_password(self):
        new_password = self.le_password.text()
        confirmation = self.le_password_confirm.text()

        problem = password_problem(new_password, confirmation)
        if problem is not None:
            QtWidgets.QMessageBox.warning(self, "Fehler", problem)
            self.le_password_confirm.clear()
            self.le_password_confirm.setFocus()
            return

        self.pb_progress.setValue(30)
        QtWidgets.QApplication.processEvents()

        try:
            storage.change_password(self.connection, new_password)
        except (ValueError, sqlite.DatabaseError) as error:
            self.pb_progress.setValue(0)
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Passwortänderung fehlgeschlagen:\n{error}"
            )
            return

        self.pb_progress.setValue(100)
        QtWidgets.QMessageBox.information(
            self, "Erfolgreich", "Das Datenbankpasswort wurde geändert."
        )
        self.accept()
