from src.mainwindow.mainwindow import Mainwindow
from PyQt6 import QtWidgets, uic
import sys

if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = Mainwindow()
    start.show()
    sys.exit(app.exec())