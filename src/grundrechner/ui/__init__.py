from pathlib import Path

from PyQt6 import uic

ORDNER = Path(__file__).parent

GrundrechnerVorlage, _ = uic.loadUiType(str(ORDNER / "grundrechner.ui"))