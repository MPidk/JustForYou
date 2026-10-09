from decrypt_message.decrypt_message import DecryptMessage
from PyQt6 import QtWidgets
import sys

if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = DecryptMessage()
    start.show()
    sys.exit(app.exec())
