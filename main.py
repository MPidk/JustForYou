import sys

from PyQt6 import QtWidgets
from src.mainwindow.mainwindow import Mainwindow

if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    start = Mainwindow()
    start.show()
    sys.exit(app.exec())
