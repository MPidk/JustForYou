from functools import partial

from PyQt6.QtWidgets import QWidget

from grundrechner.ui import GrundrechnerVorlage


class GrundrechnerWidget(QWidget, GrundrechnerVorlage):
    def __init__(self) -> None:
        super().__init__()
        self.setupUi(self)
        eingabetasten = (
            self.btn_0, self.btn_1, self.btn_2, self.btn_3, self.btn_4,
            self.btn_5, self.btn_6, self.btn_7, self.btn_8, self.btn_9,
            self.btn_komma, self.btn_klammer_auf, self.btn_klammer_zu,
            self.btn_plus, self.btn_minus, self.btn_mal, self.btn_geteilt,
        )
        for taste in eingabetasten:
            taste.clicked.connect(partial(self.anzeige.insertPlainText, taste.text()))
        self.btn_loeschen.clicked.connect(self.anzeige.clear)