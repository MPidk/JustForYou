import sys

from PyQt6 import QtWidgets

from database.storage import database_exists
from db_encryption.decrypt_message import DecryptMessage
from db_encryption.setup_password import SetupPassword
from modulregister.registry import (
    STATUS_ACTIVE,
    ModuleSelectionError,
    load_branch_modules,
    register_modules,
)

REGISTER_FLAG = "--register-modules"


def register() -> int:
    """Prüft die gewählten Module und protokolliert sie; 0 nur, wenn alle aktiv sind."""
    try:
        statuses = register_modules()
    except ModuleSelectionError as error:
        print(f"Ungültige Modulauswahl: {error}")
        return 2
    for key, status in statuses.items():
        print(f"{key}: {status}")
    return 0 if all(status == STATUS_ACTIVE for status in statuses.values()) else 1


def password_dialog() -> SetupPassword | DecryptMessage:
    """Erster Start: Passwort festlegen, danach: Ergebnisliste entsperren."""
    if database_exists():
        return DecryptMessage()
    return SetupPassword()


def main():
    if REGISTER_FLAG in sys.argv[1:]:
        sys.exit(register())

    app = QtWidgets.QApplication(sys.argv)

    try:
        modules = load_branch_modules()
    except ModuleSelectionError as error:
        QtWidgets.QMessageBox.critical(None, "JustForYou", f"Ungültige Modulauswahl:\n{error}")
        sys.exit(2)

    dialog = password_dialog()
    if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        sys.exit(0)

    from mainwindow.mainwindow import Mainwindow

    window = Mainwindow(dialog.connection, modules)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
