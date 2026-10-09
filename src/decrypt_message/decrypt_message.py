import sys
from pathlib import Path
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import pyqtSlot

BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "decrypt_message.ui"

class DecryptMessage(QtWidgets.QDialog):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)

        self.pb_decrypt.setValue(0)

    @pyqtSlot()
    def on_le_password_textChanged(self):
        password = self.le_password.text()

    @pyqtSlot()
    def on_cb_show_clicked(self):
        if self.cb_show.isChecked():
            self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal)
        else:
            self.le_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

    @pyqtSlot()
    def on_bb_decrypt_accepted(self):
        pass

    @pyqtSlot()
    def on_bb_decrypt_rejected(self):
        sys.exit(0)


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = DecryptMessage()
    start.show()
    sys.exit(app.exec())
