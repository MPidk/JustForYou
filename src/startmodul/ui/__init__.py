from pathlib import Path

from PyQt6 import uic

ORDNER = Path(__file__).parent

HauptfensterVorlage, _ = uic.loadUiType(str(ORDNER / "hauptfenster.ui"))
HistorieVorlage, _ = uic.loadUiType(str(ORDNER / "historie.ui"))