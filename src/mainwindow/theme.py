"""Retro-Stil: Schriften, Farben und Stylesheet aus ui/retro.qss für Hell und Dunkel."""

import re
from functools import cache
from pathlib import Path

from PyQt6 import QtWidgets
from PyQt6.QtGui import QColor, QFontDatabase

from mainwindow.appearance_dialog import (
    Appearance,
    clamp_font_size,
    contrast_ratio,
    normalize_color,
    text_color_for,
)

UI_DIR = Path(__file__).resolve().parent / "ui"
STYLE_FILE = UI_DIR / "retro.qss"
FONT_DIR = UI_DIR / "fonts"
ICON_DIR = UI_DIR / "icons"
DARK = "dark"
LIGHT = "light"
BACKGROUNDS = {DARK: "#000000", LIGHT: "#F2F2F2"}
BASE_FONT_SIZE = 10
FONT_PIXELS = re.compile(r"(font-size:\s*)([0-9]+)px")
ICON_URL = re.compile(r"url\(icons/([A-Za-z0-9_.-]+)\)")
KEY_DESIGN_SIZE = 64
SMALL_KEYS = ("btn_calc_fraction", "btn_calc_frac_toggle", "btn_calc_ans", "btn_ok")
KEY_FONT_SIZES = (
    ('QPushButton[role="digit"]', 26),
    ('QPushButton[role="op"]', 30),
    ('QPushButton[role="func"]', 22),
    (", ".join(f"QPushButton#{name}" for name in SMALL_KEYS), 14),
)
SWITCH_FONT_SIZE = 15
ACCENTS = ("#FF9F0A", "#9A5200")
MIN_ACCENT_CONTRAST = 3.0
MUTED_SHARE = 0.62
HOVER_SHARE = 0.2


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


def font_percent(size: int) -> int:
    """Schriftgröße in pt als Skalierung in Prozent (10 pt = 100 %)."""
    return round(clamp_font_size(size) * 100 / BASE_FONT_SIZE)


def scaled(value: int, percent: int) -> int:
    """Pixelwert in Prozent skalieren; 0 und QWIDGETSIZE_MAX bleiben."""
    if value <= 0 or value >= QtWidgets.QWIDGETSIZE_MAX:
        return value
    return max(1, round(value * percent / 100))


def mix(first: str, second: str, share: float) -> str:
    """Mischfarbe aus ``share`` Anteilen ``first`` und dem Rest ``second`` als #RRGGBB."""
    a, b = QColor(first), QColor(second)
    mixed = QColor(
        round(a.red() * share + b.red() * (1 - share)),
        round(a.green() * share + b.green() * (1 - share)),
        round(a.blue() * share + b.blue() * (1 - share)),
    )
    return str(mixed.name()).upper()


def accent_for(background: str) -> str:
    """Orange, wenn es auf ``background`` lesbar ist, sonst Schwarz oder Weiß."""
    for color in ACCENTS:
        if contrast_ratio(color, background) >= MIN_ACCENT_CONTRAST:
            return color
    return text_color_for(background)


def colors_for(background: str) -> dict[str, str]:
    """Textfarben, die auf dem gewählten Hintergrund lesbar sind."""
    text = text_color_for(background)
    return {
        "@BACKGROUND@": background,
        "@TEXT@": text,
        "@MUTED@": mix(text, background, MUTED_SHARE),
        "@ACCENT@": accent_for(background),
        "@HOVER@": mix(text, background, HOVER_SHARE),
    }


def font_family(family: str) -> str:
    """Schriftfamilie als Stylesheet-Zeichenkette; Sonderzeichen werden entfernt."""
    cleaned = family.replace('"', "").replace("\\", "").replace(";", "").strip()
    return f'"{cleaned}"' if cleaned else "sans-serif"


def stylesheet(appearance: Appearance) -> str:
    """
    Retro-Stylesheet für die gewählte Darstellung.

    Die Grundschrift steht in pt im Stylesheet, alle übrigen Schriftgrößen
    (px) wachsen im selben Verhältnis mit (10 pt = 100 %). Hintergrund und
    die darauf lesbaren Textfarben gelten für das Hauptfenster und alle
    Dialoge, die es öffnet.
    """
    size = clamp_font_size(appearance.size)
    percent = font_percent(size)
    sheet = FONT_PIXELS.sub(
        lambda match: f"{match.group(1)}{scaled(int(match.group(2)), percent)}px", _template()
    )
    tokens = {
        "@FONT_FAMILY@": font_family(appearance.family),
        "@FONT_SIZE@": f"{size}pt",
        **colors_for(normalize_color(appearance.background)),
    }
    for token, value in tokens.items():
        sheet = sheet.replace(token, value)
    return sheet


def keypad_stylesheet(key: int) -> str:
    """Runde Tasten und Schrift passend zur aktuellen Tastengröße."""
    rules = [
        'QPushButton[role="digit"], QPushButton[role="op"], QPushButton[role="func"] '
        f"{{ border-radius: {key // 2}px; }}",
        f"QPushButton#btn_view_theme {{ font-size: {SWITCH_FONT_SIZE}px; }}",
    ]
    for selector, size in KEY_FONT_SIZES:
        rules.append(f"{selector} {{ font-size: {round(size * key / KEY_DESIGN_SIZE)}px; }}")
    return "\n".join(rules)
