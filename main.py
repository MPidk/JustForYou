import sys
from PyQt6 import QtWidgets

from decrypt_message.decrypt_message import DecryptMessage
from mainwindow.mainwindow import Mainwindow


def main():
    app = QtWidgets.QApplication(sys.argv)

    dialog = DecryptMessage()
    if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        sys.exit(0)

    window = Mainwindow(dialog.connection)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
