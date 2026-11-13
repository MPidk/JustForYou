import sys

from PyQt6 import QtWidgets

from db_encryption.decrypt_message import DecryptMessage
from mainwindow.mainwindow import Mainwindow
from modulregister.registry import STATUS_BROKEN, load_modules, register_modules

REGISTER_FLAG = "--register-modules"


def register():
    statuses = register_modules()
    for key, status in statuses.items():
        print(f"{key}: {status}")
    return 1 if STATUS_BROKEN in statuses.values() else 0


def main():
    if REGISTER_FLAG in sys.argv[1:]:
        sys.exit(register())

    app = QtWidgets.QApplication(sys.argv)

    dialog = DecryptMessage()
    if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        sys.exit(0)

    window = Mainwindow(dialog.connection, load_modules())
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
