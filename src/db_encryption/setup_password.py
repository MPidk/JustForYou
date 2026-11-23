from pathlib import Path

from config import MIN_PASSWORD_LENGTH
from PyQt6 import QtWidgets, uic
from sqlcipher3 import dbapi2 as sqlite

from database.storage import create_database, database_path

UI_FILE = Path(__file__).resolve().parent / "ui" / "setup_password.ui"

INTRO = (
    "Die Ergebnisliste wird verschlüsselt gespeichert. Bitte legen Sie ein Passwort fest "
    "(mindestens {length} Zeichen). Ohne dieses Passwort lässt sich die Ergebnisliste "
    "nicht mehr öffnen."
)


def password_problem(password: str, confirmation: str) -> str | None:
    """Fehlermeldung für ein neues Passwort oder None, wenn es verwendet werden kann."""
    if not password:
        return "Bitte ein Passwort eingeben."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Das Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen lang sein."
    if "\x00" in password:
        return "Das Passwort enthält ein ungültiges Zeichen."
    if password != confirmation:
        return "Die Passwörter stimmen nicht überein."
    return None


class SetupPassword(QtWidgets.QDialog):
    """Erster Start: Passwort festlegen und die verschlüsselte Ergebnisliste anlegen."""

    def __init__(self, path: Path | None = None, parent=None):
        super().__init__(parent)
        uic.loadUi(str(UI_FILE), self)
        self.db_path = path or database_path()
        self.connection = None
        self.password: str | None = None

        self.lbl_intro.setText(INTRO.format(length=MIN_PASSWORD_LENGTH))
        self.cb_show.toggled.connect(self._toggle_password_visibility)
        self.bb_setup.accepted.connect(self.save_password)
        self.bb_setup.rejected.connect(self.reject)

    def _toggle_password_visibility(self, visible: bool):
        mode = (
            QtWidgets.QLineEdit.EchoMode.Normal
            if visible
            else QtWidgets.QLineEdit.EchoMode.Password
        )
        self.le_password.setEchoMode(mode)
        self.le_password_confirm.setEchoMode(mode)

    def save_password(self):
        password = self.le_password.text()
        problem = password_problem(password, self.le_password_confirm.text())
        if problem is not None:
            QtWidgets.QMessageBox.warning(self, "Fehler", problem)
            self.le_password_confirm.clear()
            self.le_password.setFocus()
            return

        try:
            connection = create_database(self.db_path, password)
        except (OSError, ValueError, sqlite.DatabaseError) as error:
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Die Ergebnisliste konnte nicht angelegt werden:\n{error}"
            )
            return

        self.connection = connection
        self.password = password
        self.accept()

