"""Retro-Stil: Schriften, Farben und Stylesheet aus ui/retro.qss für Hell und Dunkel."""

import re
from functools import cache
from pathlib import Path

from PyQt6 import QtWidgets
from PyQt6.QtGui import QFontDatabase, QIcon

from auslieferung.schemes import (
    ColorScheme,
    contrast_ratio,
    key_colors,
    mix,
    normalize_color,
    text_color_for,
)
from mainwindow.appearance_dialog import Appearance, clamp_font_size

UI_DIR = Path(__file__).resolve().parent / "ui"
STYLE_FILE = UI_DIR / "retro.qss"
FONT_DIR = UI_DIR / "fonts"
ICON_DIR = UI_DIR / "icons"
APP_ICON = ICON_DIR / "app-icon.ico"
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


def app_icon() -> QIcon:
    """
    Programmsymbol für Fenster, Dialoge und Taskleiste (``ui/icons/app-icon.ico``).

    Die .ico enthält jede Größe von 16 bis 256 px einzeln pixelgenau gezeichnet;
    aus dem SVG müsste Qt kleine Größen herunterrechnen, dann wirkt das Symbol
    unscharf. Dieselbe Datei ist das Dateisymbol der .exe (``justforyou.spec``),
    ``app-icon.svg`` daneben ist nur die Vorlage in groß.
    """
    return QIcon(str(APP_ICON))


@cache
def _template() -> str:
    """Stylesheet-Vorlage laden und Symbolpfade absolut machen."""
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


def accent_for(background: str, accent: str) -> str:
    """
    Akzentfarbe als Schrift auf ``background``.

    Der Akzent selbst, wenn er dort lesbar ist, sonst seine abgedunkelte
    Fassung, sonst Schwarz oder Weiß.
    """
    for color in (normalize_color(accent), key_colors(accent).readable):
        if contrast_ratio(color, background) >= MIN_ACCENT_CONTRAST:
            return color
    return text_color_for(background)


def colors_for(background: str, accent: str) -> dict[str, str]:
    """Textfarben, die auf dem Fensterhintergrund lesbar sind."""
    text = text_color_for(background)
    return {
        "@BACKGROUND@": background,
        "@TEXT@": text,
        "@MUTED@": mix(text, background, MUTED_SHARE),
        "@ACCENT@": accent_for(background, accent),
        "@HOVER@": mix(text, background, HOVER_SHARE),
    }


def scheme_tokens(scheme: ColorScheme) -> dict[str, str]:
    """
    Akzentfamilie des Farbschemas für die Platzhalter in ``retro.qss``.

    Das Stylesheet enthält Dunkel und Hell zugleich (Hell über ``theme="light"``),
    deshalb stehen immer beide Familien darin.
    """
    dark = key_colors(scheme.dark_accent)
    light = key_colors(scheme.light_accent)
    return {
        "@KEY@": dark.base,
        "@KEY_TOP@": dark.top,
        "@KEY_BOTTOM@": dark.bottom,
        "@KEY_HOVER@": dark.hover,
        "@KEY_HOVER_TOP@": dark.hover_top,
        "@KEY_HOVER_BOTTOM@": dark.hover_bottom,
        "@KEY_ON@": dark.on,
        "@KEY_LABEL@": dark.label,
        "@LIGHT_KEY@": light.base,
        "@LIGHT_KEY_TOP@": light.top,
        "@LIGHT_KEY_BOTTOM@": light.bottom,
        "@LIGHT_KEY_BORDER@": light.border,
        "@LIGHT_KEY_ON@": light.on,
        "@LIGHT_KEY_LABEL@": light.label,
        "@LIGHT_TEXT_ACCENT@": light.readable,
    }


def font_family(family: str) -> str:
    """Schriftfamilie als Stylesheet-Zeichenkette; Sonderzeichen werden entfernt."""
    cleaned = family.replace('"', "").replace("\\", "").replace(";", "").strip()
    return f'"{cleaned}"' if cleaned else "sans-serif"


def stylesheet(appearance: Appearance, scheme: ColorScheme, theme: str) -> str:
    """
    Retro-Stylesheet für die gewählte Darstellung und das Farbschema.

    Die Grundschrift steht in pt im Stylesheet, alle übrigen Schriftgrößen
    (px) wachsen im selben Verhältnis mit (10 pt = 100 %). Der Hintergrund
    des Schemas für ``theme`` und die darauf lesbaren Textfarben gelten für
    das Hauptfenster und alle Dialoge, die es öffnet.
    """
    size = clamp_font_size(appearance.size)
    percent = font_percent(size)
    sheet = FONT_PIXELS.sub(
        lambda match: f"{match.group(1)}{scaled(int(match.group(2)), percent)}px", _template()
    )
    tokens = {
        "@FONT_FAMILY@": font_family(appearance.family),
        "@FONT_SIZE@": f"{size}pt",
        **colors_for(scheme.background(theme), scheme.accent(theme)),
        **scheme_tokens(scheme),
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
