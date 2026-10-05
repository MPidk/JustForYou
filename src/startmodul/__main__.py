import sys

from PyQt6.QtWidgets import QApplication

from startmodul.darstellung import Darstellung
from startmodul.hauptfenster import Hauptfenster


def main() -> None:
    app = QApplication(sys.argv)
    fenster = Hauptfenster(Darstellung(app))
    fenster.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()