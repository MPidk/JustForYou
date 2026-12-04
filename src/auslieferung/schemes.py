"""
Farbschemata für die Auslieferung, ohne Qt (auch für den Konfigurator).

Ein Farbschema legt für Dunkel und Hell je den Fensterhintergrund und die
Akzentfarbe fest. Alle Abstufungen der Akzentfarbe (Verlauf und Hover der
Tasten, Rand, lesbare Schrift) leitet ``key_colors`` nach denselben Anteilen
ab, mit denen das ursprüngliche Orange gestaltet war. So ist jedes Schema
gleich aufgebaut, und ein neues Schema braucht nur vier Farben. Unser Kunde
gibt seinen Endkunden bis zu ``MAX_SCHEMES`` Schemata frei.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

DARK = "dark"
LIGHT = "light"
BLACK = "#000000"
WHITE = "#FFFFFF"
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
MAX_SCHEMES = 4
DEFAULT_SCHEME = "orange"
MIN_TEXT_CONTRAST = 4.5
LIGHT_TEXT_SURFACE = "#EBEBEB"
DARK_KEY_LABEL = "#1C1C1C"
TOP_SHARE = 0.58
BOTTOM_SHARE = 0.88
HOVER_SHARE = 0.79
HOVER_TOP_SHARE = 0.45
HOVER_BOTTOM_SHARE = 0.92
BORDER_SHARE = 0.8
DARKEN_STEP = 0.02
CUSTOM_PREFIX = "eigen_"
MAX_TITLE = 30
MIN_CUSTOM_CONTRAST = 3.0


def normalize_color(color: str) -> str:
    """Prüft eine Farbe im Format #RRGGBB und gibt sie in Großbuchstaben zurück."""
    if HEX_COLOR.fullmatch(color.strip()) is None:
        raise ValueError(f"Farbe muss als #RRGGBB angegeben werden, nicht {color!r}.")
    return color.strip().upper()


def _channels(color: str) -> tuple[int, int, int]:
    """Farbe in Rot-, Grün- und Blauanteil (0 bis 255) zerlegen."""
    value = normalize_color(color)
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def relative_luminance(color: str) -> float:
    """Relative Leuchtdichte nach WCAG 2 (0 = Schwarz, 1 = Weiß)."""

    def linear(channel: int) -> float:
        """Farbkanal von sRGB in einen linearen Anteil (0 bis 1) umrechnen."""
        share = channel / 255
        return share / 12.92 if share <= 0.04045 else ((share + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in _channels(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    """Kontrastverhältnis zweier Farben nach WCAG 2 (1 bis 21)."""
    light, dark = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def text_color_for(background: str) -> str:
    """Schwarz oder Weiß, je nachdem, was auf ``background`` besser lesbar ist."""
    if contrast_ratio(background, BLACK) >= contrast_ratio(background, WHITE):
        return BLACK
    return WHITE


def mix(first: str, second: str, share: float) -> str:
    """Mischfarbe aus ``share`` Anteilen ``first`` und dem Rest ``second`` als #RRGGBB."""
    mixed = (
        round(a * share + b * (1 - share))
        for a, b in zip(_channels(first), _channels(second), strict=True)
    )
    return "#" + "".join(f"{channel:02X}" for channel in mixed)


def darkened_for(color: str, surface: str, minimum: float = MIN_TEXT_CONTRAST) -> str:
    """``color`` so wenig wie nötig abgedunkelt, dass es als Schrift auf ``surface`` lesbar ist."""
    base = normalize_color(color)
    candidate, share = base, 1.0
    while contrast_ratio(candidate, surface) < minimum and share > 0:
        share = round(share - DARKEN_STEP, 2)
        candidate = mix(base, BLACK, share)
    return candidate


@dataclass(frozen=True)
class KeyColors:
    """
    Akzentfamilie für eine Helligkeit.

    ``base`` füllt Operator- und Haupttasten, ``top``/``bottom`` und die
    ``hover``-Farben bilden deren gewölbten Verlauf. ``on`` ist Schwarz oder
    Weiß für Schrift auf ``base`` (Auswahl, Menü), ``label`` die Beschriftung
    der Taste selbst. ``readable`` ist der Akzent als Schrift auf hellen Flächen.
    """

    base: str
    top: str
    bottom: str
    hover: str
    hover_top: str
    hover_bottom: str
    border: str
    on: str
    label: str
    readable: str


def key_colors(accent: str) -> KeyColors:
    """Alle Abstufungen einer Akzentfarbe (Anteile wie beim ursprünglichen Orange)."""
    base = normalize_color(accent)
    on = text_color_for(base)
    return KeyColors(
        base=base,
        top=mix(base, WHITE, TOP_SHARE),
        bottom=mix(base, BLACK, BOTTOM_SHARE),
        hover=mix(base, WHITE, HOVER_SHARE),
        hover_top=mix(base, WHITE, HOVER_TOP_SHARE),
        hover_bottom=mix(base, BLACK, HOVER_BOTTOM_SHARE),
        border=mix(base, BLACK, BORDER_SHARE),
        on=on,
        label=DARK_KEY_LABEL if on == BLACK else WHITE,
        readable=darkened_for(base, LIGHT_TEXT_SURFACE),
    )


@dataclass(frozen=True)
class ColorScheme:
    """Farbschema: Name und je für Dunkel und Hell Fensterhintergrund und Akzentfarbe."""

    key: str
    title: str
    dark_background: str
    dark_accent: str
    light_background: str
    light_accent: str

    def background(self, theme: str) -> str:
        """Fensterhintergrund für ``theme`` (``DARK`` oder ``LIGHT``)."""
        return self.light_background if theme == LIGHT else self.dark_background

    def accent(self, theme: str) -> str:
        """Akzentfarbe der Tasten für ``theme`` (``DARK`` oder ``LIGHT``)."""
        return self.light_accent if theme == LIGHT else self.dark_accent


SCHEMES: tuple[ColorScheme, ...] = (
    ColorScheme("orange", "Orange", "#000000", "#FF9F0A", "#F2F2F2", "#FF9500"),
    ColorScheme("blau", "Blau", "#000000", "#0A84FF", "#F2F2F2", "#007AFF"),
    ColorScheme("gruen", "Grün", "#000000", "#30D158", "#F2F2F2", "#34C759"),
    ColorScheme("rot", "Rot", "#000000", "#FF453A", "#F2F2F2", "#FF3B30"),
    ColorScheme("violett", "Violett", "#000000", "#BF5AF2", "#F2F2F2", "#AF52DE"),
    ColorScheme("tuerkis", "Türkis", "#000000", "#64D2FF", "#F2F2F2", "#32ADE6"),
    ColorScheme("gelb", "Gelb", "#000000", "#FFD60A", "#F2F2F2", "#FFCC00"),
    ColorScheme("pink", "Pink", "#000000", "#FF375F", "#F2F2F2", "#FF2D55"),
    ColorScheme("nachtblau", "Nachtblau", "#0B1526", "#5E9BFF", "#EAF0F8", "#2F6FE0"),
    ColorScheme("waldgruen", "Waldgrün", "#0D1A12", "#4CD08A", "#EEF5EF", "#2E9D5E"),
)


def scheme_keys() -> tuple[str, ...]:
    """Schlüssel aller Farbschemata in fester Reihenfolge."""
    return tuple(scheme.key for scheme in SCHEMES)


def schemes_for(keys: Sequence[str] | None) -> tuple[ColorScheme, ...]:
    """
    Schlüssel in SCHEMES nachschlagen; ValueError bei unbekannten, doppelten oder zu vielen.

    ``None`` bedeutet alle (Entwicklungsbetrieb). Unbekannte oder doppelte
    Schlüssel und mehr als ``MAX_SCHEMES`` Schemata sind ein Fehler.
    """
    if keys is None:
        return SCHEMES
    known = {scheme.key: scheme for scheme in SCHEMES}
    unknown = [key for key in keys if key not in known]
    if unknown:
        raise ValueError(f"Unbekannte Farbschemata: {', '.join(unknown)}.")
    if len(set(keys)) != len(keys):
        raise ValueError("Ein Farbschema ist doppelt gewählt.")
    if not 1 <= len(keys) <= MAX_SCHEMES:
        raise ValueError(f"Es sind 1 bis {MAX_SCHEMES} Farbschemata erlaubt, nicht {len(keys)}.")
    return tuple(known[key] for key in keys)


def custom_scheme(
    key: str,
    title: str,
    dark_background: str,
    dark_accent: str,
    light_background: str,
    light_accent: str,
) -> ColorScheme:
    """
    Benutzerdefiniertes Farbschema aus vier freien RGB-Farben (Konfigurator).

    Der Schlüssel beginnt mit ``CUSTOM_PREFIX``, damit er nie mit einer Vorlage
    zusammenfällt. Der Akzent muss sich vom dunklen Hintergrund abheben
    (Kontrast mindestens ``MIN_CUSTOM_CONTRAST``); Schrift, Verlauf und die
    lesbare Akzentschrift auf Hell leitet das Programm wie bei den Vorlagen ab.
    """
    name = title.strip()
    if not key.startswith(CUSTOM_PREFIX) or not key[len(CUSTOM_PREFIX):].isalnum():
        raise ValueError(f"Ungültiger Schlüssel für ein eigenes Farbschema: {key!r}.")
    if not name or len(name) > MAX_TITLE:
        raise ValueError(f"Der Name des Farbschemas muss 1 bis {MAX_TITLE} Zeichen haben.")
    scheme = ColorScheme(
        key,
        name,
        normalize_color(dark_background),
        normalize_color(dark_accent),
        normalize_color(light_background),
        normalize_color(light_accent),
    )
    contrast = contrast_ratio(scheme.dark_accent, scheme.dark_background)
    if contrast < MIN_CUSTOM_CONTRAST:
        raise ValueError(
            f"Der Akzent hebt sich im Dunkel-Modus zu wenig vom Hintergrund ab "
            f"(Kontrast {contrast:.1f}, mindestens {MIN_CUSTOM_CONTRAST:.0f})."
        )
    return scheme


def resolve_schemes(
    items: Sequence[str | ColorScheme] | None,
) -> tuple[ColorScheme, ...]:
    """
    Schlüssel in SCHEMES nachschlagen, eigene ColorScheme direkt; Unbekannte/Doppelte/Anzahl prüfen.

    ``None`` bedeutet alle Vorlagen. Es gelten dieselben Regeln wie bei
    ``schemes_for``: 1 bis ``MAX_SCHEMES``, kein Schlüssel doppelt.
    """
    if items is None:
        return SCHEMES
    known = {scheme.key: scheme for scheme in SCHEMES}
    unknown = [item for item in items if isinstance(item, str) and item not in known]
    if unknown:
        raise ValueError(f"Unbekannte Farbschemata: {', '.join(unknown)}.")
    schemes = tuple(known[item] if isinstance(item, str) else item for item in items)
    keys = [scheme.key for scheme in schemes]
    if len(set(keys)) != len(keys):
        raise ValueError("Ein Farbschema ist doppelt gewählt.")
    if not 1 <= len(keys) <= MAX_SCHEMES:
        raise ValueError(f"Es sind 1 bis {MAX_SCHEMES} Farbschemata erlaubt, nicht {len(keys)}.")
    return schemes


def scheme_or_default(key: str, allowed: Sequence[ColorScheme]) -> ColorScheme:
    """
    Das erlaubte Schema mit Schlüssel ``key``.

    Ist es nicht erlaubt (z. B. eine alte Einstellung), gilt das erste erlaubte:
    Bei einer Lieferung ist das die erste Wahl unseres Kunden, ohne Lieferung
    ``DEFAULT_SCHEME``, weil es im Katalog vorne steht.
    """
    known = {scheme.key: scheme for scheme in allowed}
    return known.get(key) or allowed[0]
