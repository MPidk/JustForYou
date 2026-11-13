import re
from functools import cache
from pathlib import Path

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtGui import QFontDatabase

UI_DIR = Path(__file__).resolve().parent / "ui"
STYLE_FILE = UI_DIR / "retro.qss"
FONT_DIR = UI_DIR / "fonts"
ICON_DIR = UI_DIR / "icons"
DARK = "dark"
LIGHT = "light"
PIXELS = re.compile(r"\b([0-9]+)px\b")
ICON_URL = re.compile(r"url\(icons/([A-Za-z0-9_.-]+)\)")
KEY_DESIGN_SIZE = 64
SMALL_KEYS = ("btn_calc_transfer", "btn_calc_frac_toggle", "btn_calc_ans")
KEY_FONT_SIZES = (
    ('QPushButton[role="digit"]', 26),
    ('QPushButton[role="op"]', 30),
    ('QPushButton[role="func"]', 22),
    (", ".join(f"QPushButton#{name}" for name in SMALL_KEYS), 14),
)


@cache
def load_fonts() -> tuple[str, ...]:
    """Lädt die Siebensegment-Schrift für das Display einmal pro Programmstart."""
    families: list[str] = []
    for path in sorted(FONT_DIR.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        families.extend(QFontDatabase.applicationFontFamilies(font_id))
    return tuple(dict.fromkeys(families))


@cache
def _template() -> str:
    text = STYLE_FILE.read_text(encoding="utf-8")
    return ICON_URL.sub(lambda match: f'url("{(ICON_DIR / match.group(1)).as_posix()}")', text)


def scaled(value: int, percent: int) -> int:
    if value <= 0 or value >= QtWidgets.QWIDGETSIZE_MAX:
        return value
    return max(1, round(value * percent / 100))


def scaled_size(size: QtCore.QSize, percent: int) -> QtCore.QSize:
    return QtCore.QSize(scaled(size.width(), percent), scaled(size.height(), percent))


def stylesheet(percent: int = 100) -> str:
    """Retro-Stylesheet, alle Pixelangaben auf die gewählte Größe umgerechnet."""
    return PIXELS.sub(lambda match: f"{scaled(int(match.group(1)), percent)}px", _template())


def keypad_stylesheet(key: int) -> str:
    """Runde Tasten und Schrift passend zur aktuellen Tastengröße."""
    rules = [
        'QPushButton[role="digit"], QPushButton[role="op"], QPushButton[role="func"] '
        f"{{ border-radius: {key // 2}px; }}"
    ]
    for selector, size in KEY_FONT_SIZES:
        rules.append(f"{selector} {{ font-size: {round(size * key / KEY_DESIGN_SIZE)}px; }}")
    return "\n".join(rules)


def repolish(widget: QtWidgets.QWidget) -> None:
    """Wendet das Stylesheet neu an, nachdem sich eine Eigenschaft geändert hat."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def restyle(widget: QtWidgets.QWidget, name: str, value: object) -> None:
    widget.setProperty(name, value)
    repolish(widget)
