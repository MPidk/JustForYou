"""GUI-Prototyp von JustForYou für das Kundengespräch mit KWD.

Klickbarer Entwurf nach Pflichtenheft Kap. 7.2 im Retro-Stil vom 13.11.2026.
Zu sehen sind Oberfläche und Ablauf: Startfenster mit Ergebnisliste, drei
Branchenmodule, Grundrechner, Eingabemodul und Darstellungsdialog.

Bewusst unfertig: Die Ergebnisliste enthält Beispieldaten, gerechnet wird nur
der Ratenkredit mit vorgegebener Laufzeit (/F310/, Testfall /T30/). Es gibt
keine Datenbank, kein Passwort und keine Verbindung zu den echten Modulen.

Start aus dem Projektordner:  python src/prototyp/gui_prototyp.py
"""

import re
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import cache, partial
from html import escape
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

HERE = Path(__file__).resolve().parent
STYLE_FILE = HERE / "retro_prototyp.qss"
FONT_DIR = HERE / "fonts"
TITLE = "JustForYou – GUI-Prototyp"
DARK = "dark"
LIGHT = "light"
DEFAULT_POINT_SIZE = 10
POINT_SIZES = tuple(range(10, 33, 2))
FONT_SIZE = re.compile(r"font-size:\s*([0-9]+)px")
KEY = 64
KEY_GAP = 12
CENT = Decimal("0.01")
DEMO_FUNCTION = "credit_term"
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
DAY_COLORS = {DARK: "#FF9F0A", LIGHT: "#9A5200"}
KEYPAD_RULES = """
QFrame#frm_calc_body QPushButton[role="digit"] { font-size: 26px; }
QFrame#frm_calc_body QPushButton[role="op"] { font-size: 30px; }
QFrame#frm_calc_body QPushButton[role="func"] { font-size: 20px; }
QFrame#frm_calc_body QPushButton[role="primary"] { font-size: 20px; }
QFrame#frm_calc_body QPushButton[small="true"] { font-size: 13px; }
QFrame#frm_calc_body QPushButton#btn_view_theme { font-size: 15px; }
"""
CALC_KEYS = (
    (("C", "func"), ("(", "func"), (")", "func"), ("⌫", "func")),
    (("Übern.", "func"), ("a/b ⇄ ,", "func"), ("Ans", "func"), ("÷", "op")),
    (("7", "digit"), ("8", "digit"), ("9", "digit"), ("×", "op")),
    (("4", "digit"), ("5", "digit"), ("6", "digit"), ("−", "op")),
    (("1", "digit"), ("2", "digit"), ("3", "digit"), ("+", "op")),
    (("±", "digit"), ("0", "digit"), (",", "digit"), ("=", "op")),
)
OPERATORS = ("÷", "×", "−", "+")
CALC_NOTICES = {
    "=": "Prototyp: Hier rechnet später der Grundrechner (Punkt vor Strich, Klammern).",
    "Übern.": "Prototyp: Übernimmt das Ergebnis einer Nebenrechnung als Parameter.",
    "a/b ⇄ ,": "Prototyp: Schaltet das Ergebnis zwischen Bruch und Dezimalzahl um.",
    "Ans": "Prototyp: Setzt das letzte Ergebnis ein.",
}
CREDIT_HELP = (
    "Monatszins q = Zinssatz ÷ 12 ÷ 100\n\n"
    "Rate = Kreditbetrag × q ÷ (1 − (1 + q)^−Laufzeit), auf Cent gerundet\n\n"
    "Die letzte Rate (Schlussrate) gleicht die Rundung aus.\n"
    "Zinsen gesamt = Summe aller Raten − Kreditbetrag"
)
SIDE_CALCULATION_TEXT = (
    "Im fertigen Programm wird hier der Grundrechner für eine Nebenrechnung freigegeben. "
    "Mit „Übern.“ wird das Ergebnis als Parameter übernommen, in der Ergebnisliste "
    "steht die Rechnung mit „NR:“ davor.\n\nIm Prototyp ist das noch nicht verbunden."
)
ABOUT_TEXT = (
    "GUI-Prototyp für das Kundengespräch (Pflichtenheft Kap. 7.2).\n\n"
    "Zeigt: Startfenster mit Ergebnisliste nach Tagen, drei Branchenmodule als "
    "Gerät mit Wahlschalter, Grundrechner, Eingabemodul mit Bildschirmtastatur "
    "und gesperrten Tasten, Darstellung (Schrift, Größe, Farbe, Hell/Dunkel).\n\n"
    "Noch nicht enthalten: echte Berechnungen (außer Ratenkredit mit vorgegebener "
    "Laufzeit), Nebenrechnung, verschlüsselte Speicherung und Passwortabfrage."
)


@dataclass(frozen=True)
class Param:
    """Ein Parameter, den das Eingabemodul abfragt."""

    name: str
    unit: str
    example: str
    minimum: float
    maximum: float
    decimals: bool = True
    negative: bool = False


@dataclass(frozen=True)
class Function:
    """Eine Funktion eines Branchenmoduls mit ihren Parametern."""

    key: str
    title: str
    description: str
    params: tuple[Param, ...]
    help_text: str = ""


@dataclass(frozen=True)
class Module:
    """Ein Branchenmodul, wie es der Kunde im Build erhält."""

    name: str
    functions: tuple[Function, ...]


AMOUNT = Param("Kreditbetrag", "€", "12000", 1, 1_000_000)
INTEREST = Param("Zinssatz", "% p. a.", "10", 0.01, 30)
MONTHS = Param("Laufzeit", "Monate", "12", 1, 600, decimals=False)
INSTALMENT = Param("Rate", "€", "500", 1, 1_000_000)
BASE = Param("Grundwert", "", "200", 0, 1_000_000_000)
PERCENT = Param("Prozentsatz", "%", "19", 0, 1000)
PERCENT_VALUE = Param("Prozentwert", "", "20", 0, 1_000_000_000)
NET = Param("Nettopreis", "€", "100", 0, 1_000_000_000)
GROSS = Param("Bruttopreis", "€", "119", 0, 1_000_000_000)
VAT = Param("MwSt-Satz", "%", "19", 0, 100)

MODULES = (
    Module(
        "Prozent",
        (
            Function("percent_add", "% dazu", "vermehrter Grundwert", (BASE, PERCENT)),
            Function("percent_sub", "% weg", "verminderter Grundwert", (BASE, PERCENT)),
            Function("percent_of", "% davon", "Prozentwert", (BASE, PERCENT)),
            Function("percent_rate", "% Satz", "Prozentsatz", (BASE, PERCENT_VALUE)),
            Function("gross", "Brutto aus Netto", "Bruttopreis und MwSt-Betrag", (NET, VAT)),
            Function("net", "Netto aus Brutto", "Nettopreis und MwSt-Betrag", (GROSS, VAT)),
        ),
    ),
    Module(
        "Kredit",
        (
            Function(
                "credit_once",
                "Einmalige Rückzahlung",
                "Rückzahlungsbetrag und Zinsen gesamt",
                (AMOUNT, INTEREST, MONTHS),
            ),
            Function(
                DEMO_FUNCTION,
                "Ratenkredit · Laufzeit vorgegeben",
                "Rate, Schlussrate und Zinsen gesamt",
                (AMOUNT, INTEREST, MONTHS),
                CREDIT_HELP,
            ),
            Function(
                "credit_rate",
                "Ratenkredit · Rate vorgegeben",
                "Laufzeit, Schlussrate und Zinsen gesamt",
                (AMOUNT, INTEREST, INSTALMENT),
            ),
        ),
    ),
    Module(
        "Mathe",
        (
            Function(
                "factorial",
                "n!",
                "Fakultät einer natürlichen Zahl",
                (Param("n", "", "5", 0, 170, decimals=False),),
            ),
            Function(
                "sqrt",
                "√x",
                "Quadratwurzel (Heron-Verfahren)",
                (Param("x", "", "2", 0, 1_000_000_000),),
            ),
            Function(
                "power",
                "xⁿ",
                "Potenz, auch mit Bruch als Exponent",
                (
                    Param("Basis", "", "2", -1_000_000, 1_000_000, negative=True),
                    Param("Exponent", "", "-2", -1000, 1000, negative=True),
                ),
            ),
            Function(
                "primes",
                "Primzahlen",
                "alle Primzahlen in einem Bereich",
                (
                    Param("Untergrenze", "", "10", 2, 1_000_000, decimals=False),
                    Param("Obergrenze", "", "30", 2, 1_000_000, decimals=False),
                ),
            ),
            Function(
                "fraction",
                "Dezimal → Bruch",
                "gekürzter gemeiner Bruch",
                (Param("Dezimalzahl", "", "0,125", -1_000_000, 1_000_000, negative=True),),
            ),
        ),
    ),
)

EXAMPLE_HISTORY = (
    (1, "Prozent · % dazu", "200, 19 %", ("238",)),
    (
        1,
        "Kredit · Ratenkredit · Laufzeit vorgegeben",
        "12000 €, 10 % p. a., 12 Monate",
        ("Rate 1.054,99 €", "Schlussrate 1.055,00 €", "Zinsen gesamt 659,89 €"),
    ),
    (0, "NR: Grundrechner", "2 + 4 × 2,6 − 2 × (0,5 − 2)", ("15,4",)),
    (0, "Mathe · √x", "2", ("1,41421",)),
    (0, "Prozent · Brutto aus Netto", "100,00 €, 19 %", ("119,00 €", "MwSt 19,00 €")),
)


def parse_number(text: str) -> float | None:
    """Liest eine Zahl mit deutschem Dezimalkomma, None bei ungültiger Eingabe."""
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def format_plain(value: float) -> str:
    """Zahl für Hinweise: Tausenderpunkte, Dezimalkomma, keine überflüssigen Nullen."""
    if value == int(value):
        return f"{int(value):,}".replace(",", ".")
    return f"{value:g}".replace(".", ",")


def format_euro(value: Decimal) -> str:
    """Betrag auf Cent, deutsch formatiert (1.054,99 €)."""
    text = f"{value.quantize(CENT, ROUND_HALF_UP):,.2f}"
    return text.replace(",", " ").replace(".", ",").replace(" ", ".") + " €"


def instalment_plan(
    amount: float, interest: float, months: int
) -> tuple[Decimal, Decimal, Decimal]:
    """Rate, Schlussrate und Zinsen gesamt nach /F310/ (Monatszins = Jahreszins / 12)."""
    rate = interest / 1200
    instalment = Decimal(amount * rate / (1 - (1 + rate) ** -months)).quantize(CENT, ROUND_HALF_UP)
    balance = amount
    for _ in range(months - 1):
        balance = balance * (1 + rate) - float(instalment)
    last = Decimal(balance * (1 + rate)).quantize(CENT, ROUND_HALF_UP)
    total_interest = instalment * (months - 1) + last - Decimal(str(amount))
    return instalment, last, total_interest.quantize(CENT, ROUND_HALF_UP)


def day_label(day: date, today: date) -> str:
    """Datumsüberschrift der Ergebnisliste (/F20/)."""
    prefix = {0: "Heute", 1: "Gestern"}.get((today - day).days, WEEKDAYS[day.weekday()])
    return f"{prefix} · {day:%d.%m.%Y}"


@cache
def _template() -> str:
    return STYLE_FILE.read_text(encoding="utf-8")


def build_stylesheet(
    point_size: int = DEFAULT_POINT_SIZE, family: str = "", background: str = ""
) -> str:
    """Retro-Stylesheet mit umgerechneter Schriftgröße, Schriftart und Hintergrundfarbe."""
    percent = point_size * 10
    text = FONT_SIZE.sub(
        lambda match: f"font-size: {max(1, round(int(match.group(1)) * percent / 100))}px",
        _template(),
    )
    rules = [text, KEYPAD_RULES]
    if family:
        rules.append(f'QWidget {{ font-family: "{family}"; }}')
    if background:
        rules.append(
            "QMainWindow, QMainWindow[theme=\"light\"], QWidget#centralwidget, "
            "QMainWindow[theme=\"light\"] QWidget#centralwidget, QDialog, "
            f"QMainWindow[theme=\"light\"] QDialog {{ background: {background}; }}"
        )
    return "\n".join(rules)


def load_fonts() -> None:
    """Lädt die Siebensegment-Schrift für das Display."""
    for path in sorted(FONT_DIR.glob("*.ttf")):
        QtGui.QFontDatabase.addApplicationFont(str(path))


def make_label(text: str, role: str = "") -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text)
    if role:
        label.setProperty("role", role)
    return label


def make_key(text: str, role: str, width: int = KEY, height: int = KEY) -> QtWidgets.QPushButton:
    button = QtWidgets.QPushButton(text)
    button.setProperty("role", role)
    button.setFixedSize(width, height)
    button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    if len(text) > 2:
        button.setProperty("small", True)
    return button


class FunctionButton(QtWidgets.QPushButton):
    """Große Schaltfläche einer Branchenfunktion mit Kurzbeschreibung."""

    def __init__(self, function: Function) -> None:
        super().__init__()
        self.function = function
        self.setProperty("role", "function")
        self.setMinimumHeight(74)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed
        )
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 8, 22, 8)
        layout.setSpacing(2)
        for text, role in ((function.title, "fn_title"), (function.description, "fn_desc")):
            label = make_label(text, role)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(label)


class CalculatorBody(QtWidgets.QFrame):
    """Grundrechner im Gehäuse: Display und Tastenfeld, Rechenkern noch nicht angebunden."""

    notice = QtCore.pyqtSignal(str)
    theme_toggled = QtCore.pyqtSignal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("frm_calc_body")
        self.expression = EXAMPLE_HISTORY[2][2]
        self.result = EXAMPLE_HISTORY[2][3][0]
        self.showing_example = True
        self.keys: dict[str, QtWidgets.QPushButton] = {}

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 22)
        layout.setSpacing(KEY_GAP)

        head = QtWidgets.QHBoxLayout()
        head.addWidget(make_label("GRUNDRECHNER", "section"))
        head.addStretch()
        self.theme_button = QtWidgets.QPushButton("◐")
        self.theme_button.setObjectName("btn_view_theme")
        self.theme_button.setProperty("role", "switch")
        self.theme_button.setCheckable(True)
        self.theme_button.setFixedSize(50, 28)
        self.theme_button.setToolTip("Hell / Dunkel")
        self.theme_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.theme_button.toggled.connect(self.theme_toggled)
        head.addWidget(self.theme_button)
        layout.addLayout(head)

        self.display = QtWidgets.QTextEdit()
        self.display.setObjectName("te_calc_display")
        self.display.setReadOnly(True)
        self.display.setFixedHeight(104)
        self.display.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.display.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.display.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.display)

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(KEY_GAP)
        for row, keys in enumerate(CALC_KEYS):
            for column, (text, role) in enumerate(keys):
                button = make_key(text, role)
                button.clicked.connect(partial(self.press, text))
                grid.addWidget(button, row, column)
                self.keys[text] = button
        layout.addLayout(grid)
        layout.addStretch()
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Preferred
        )
        self._render()

    def press(self, key: str) -> None:
        """Verarbeitet einen Tastendruck auf dem Tastenfeld."""
        if key in CALC_NOTICES:
            self.notice.emit(CALC_NOTICES[key])
            return
        if self.showing_example:
            self.expression, self.result, self.showing_example = "", "", False
        if key == "C":
            self.expression, self.result = "", ""
        elif key == "⌫":
            self.expression = self.expression.rstrip()[:-1].rstrip()
        elif key in OPERATORS:
            self.expression = f"{self.expression.rstrip()} {key} "
        elif key == "±":
            self.expression += "−"
        else:
            self.expression += key
        self._render()

    def _render(self) -> None:
        expression = escape(self.expression) or "&nbsp;"
        result = escape(self.result) or "&nbsp;"
        self.display.setHtml(
            '<div align="right" style="font-family:\'Segoe UI\'; font-size:15px; color:#A5A5A5">'
            f"{expression}</div>"
            f'<div align="right" style="font-size:38px">{result}</div>'
        )


class HistoryList(QtWidgets.QTreeWidget):
    """Ergebnisliste als Papierstreifen, nach Tagen gegliedert (/F10/, /F20/)."""

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setUniformRowHeights(False)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.last_day: date | None = None
        self.day_items: list[QtWidgets.QTreeWidgetItem] = []
        self.entries = 0
        self.day_color = DAY_COLORS[DARK]

    def add_entry(self, day: date, title: str, params: str, results: tuple[str, ...]) -> None:
        """Hängt eine gültige Berechnung an, bei neuem Tag mit Datumsüberschrift."""
        if day != self.last_day:
            header = QtWidgets.QTreeWidgetItem([day_label(day, date.today())])
            header.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            font = header.font(0)
            font.setBold(True)
            header.setFont(0, font)
            header.setForeground(0, QtGui.QBrush(QtGui.QColor(self.day_color)))
            self.addTopLevelItem(header)
            self.day_items.append(header)
            self.last_day = day
        lines = [title, params, "⇒ " + "\n   ".join(results)]
        item = QtWidgets.QTreeWidgetItem(["\n".join(lines)])
        self.addTopLevelItem(item)
        self.entries += 1
        self.scrollToItem(item)

    def set_day_color(self, color: str) -> None:
        self.day_color = color
        for item in self.day_items:
            item.setForeground(0, QtGui.QBrush(QtGui.QColor(color)))

    def clear_entries(self) -> None:
        """Löscht die Ergebnisliste (/F40/)."""
        self.clear()
        self.day_items.clear()
        self.last_day = None
        self.entries = 0


class InputDialog(QtWidgets.QDialog):
    """Universelles Eingabemodul: fragt die Parameter einer Funktion nacheinander ab."""

    def __init__(
        self, module: Module, function: Function, parent: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.function = function
        self.index = 0
        self.texts: list[str] = []
        self.numbers: list[float] = []
        self.setWindowTitle(f"{module.name} · {function.title}")

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        body = QtWidgets.QFrame()
        body.setObjectName("frm_calc_body")
        layout = QtWidgets.QVBoxLayout(body)
        layout.setContentsMargins(24, 18, 24, 22)
        layout.setSpacing(8)
        self.progress = make_label("", "section")
        self.param_name = make_label("", "param")
        self.hint = make_label("", "hint")
        self.field = QtWidgets.QLineEdit()
        self.field.setObjectName("le_input")
        self.field.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.error = make_label("")
        self.error.setProperty("state", "error")
        self.error.setWordWrap(True)
        for widget in (self.progress, self.param_name, self.hint, self.field, self.error):
            layout.addWidget(widget)

        self.keys: dict[str, QtWidgets.QPushButton] = {}
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(KEY_GAP)
        tall = 2 * KEY + KEY_GAP
        placements = (
            ("7", "digit", 0, 0, 1, 1), ("8", "digit", 0, 1, 1, 1), ("9", "digit", 0, 2, 1, 1),
            ("⌫", "func", 0, 3, 1, 1), ("4", "digit", 1, 0, 1, 1), ("5", "digit", 1, 1, 1, 1),
            ("6", "digit", 1, 2, 1, 1), ("±", "func", 1, 3, 1, 1), ("1", "digit", 2, 0, 1, 1),
            ("2", "digit", 2, 1, 1, 1), ("3", "digit", 2, 2, 1, 1), ("OK", "primary", 2, 3, 2, 1),
            ("0", "digit", 3, 0, 1, 2), (",", "digit", 3, 2, 1, 1),
        )
        for text, role, row, column, rows, columns in placements:
            width = tall if columns == 2 else KEY
            height = tall if rows == 2 else KEY
            button = make_key(text, role, width, height)
            button.setProperty("small", False)
            button.clicked.connect(partial(self.press, text))
            grid.addWidget(button, row, column, rows, columns)
            self.keys[text] = button
        layout.addSpacing(6)
        layout.addLayout(grid)
        outer.addWidget(body)

        buttons = QtWidgets.QHBoxLayout()
        for text, slot in (
            ("Nebenrechnung", self.side_calculation),
            ("Hilfe", self.show_help),
            ("Abbrechen", self.reject),
        ):
            button = QtWidgets.QPushButton(text)
            button.setProperty("role", "tool" if text != "Abbrechen" else "")
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        outer.addLayout(buttons)

        self.keys["OK"].setDefault(True)
        self._show_param()

    @property
    def param(self) -> Param:
        return self.function.params[self.index]

    def _show_param(self) -> None:
        param = self.param
        total = len(self.function.params)
        self.progress.setText(f"PARAMETER {self.index + 1} VON {total}")
        self.param_name.setText(f"{param.name} in {param.unit}" if param.unit else param.name)
        limits = f"{format_plain(param.minimum)} bis {format_plain(param.maximum)}"
        self.hint.setText(f"erlaubt: {limits}")
        sign = "-?" if param.negative else ""
        pattern = sign + "[0-9]*" + (",[0-9]*" if param.decimals else "")
        self.field.setValidator(
            QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(f"^{pattern}$"), self.field)
        )
        self.field.clear()
        self.field.setPlaceholderText(f"z. B. {param.example}")
        self.field.setFocus()
        self.keys[","].setEnabled(param.decimals)
        self.keys["±"].setEnabled(param.negative)
        self.error.setText("")

    def press(self, key: str) -> None:
        """Bildschirmtastatur: Ziffern, Komma, Vorzeichen, Löschen, OK (/F110/)."""
        text = self.field.text()
        if key == "OK":
            self.confirm()
            return
        if key == "⌫":
            text = text[:-1]
        elif key == "±":
            text = text[1:] if text.startswith("-") else "-" + text
        elif key == "," and "," in text:
            return
        else:
            text += key
        self.field.setText(text)
        self.field.setFocus()

    def confirm(self) -> None:
        """Prüft die Eingabe gegen den Definitionsbereich und geht weiter (/F130/)."""
        param = self.param
        value = parse_number(self.field.text())
        if value is None or not param.minimum <= value <= param.maximum:
            limits = f"{format_plain(param.minimum)} bis {format_plain(param.maximum)}"
            self.error.setText(f"Bitte eine Zahl von {limits} eingeben.")
            self.field.setFocus()
            return
        self.texts.append(self.field.text())
        self.numbers.append(value)
        if self.index + 1 == len(self.function.params):
            self.accept()
            return
        self.index += 1
        self._show_param()

    def side_calculation(self) -> None:
        QtWidgets.QMessageBox.information(self, "Nebenrechnung", SIDE_CALCULATION_TEXT)

    def show_help(self) -> None:
        text = self.function.help_text or "Der Berechnungsweg für diese Funktion folgt."
        QtWidgets.QMessageBox.information(self, f"Hilfe · {self.function.title}", text)


class AppearanceDialog(QtWidgets.QDialog):
    """Darstellung: Schriftart, Schriftgröße und Hintergrundfarbe für alle Fenster (/F60/)."""

    def __init__(
        self, family: str, point_size: int, background: str, parent: QtWidgets.QWidget
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Darstellung")
        self.background = background

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        self.font_box = QtWidgets.QFontComboBox()
        self.font_box.setCurrentFont(
            QtGui.QFont(family) if family else QtWidgets.QApplication.font()
        )
        self.size_box = QtWidgets.QComboBox()
        self.size_box.addItems([f"{size} pt" for size in POINT_SIZES])
        self.size_box.setCurrentIndex(POINT_SIZES.index(point_size))
        color_row = QtWidgets.QHBoxLayout()
        self.swatch = QtWidgets.QLabel()
        self.swatch.setObjectName("lbl_swatch")
        self.swatch.setFixedSize(44, 28)
        color_button = QtWidgets.QPushButton("Farbe wählen …")
        color_button.setAutoDefault(False)
        color_button.clicked.connect(self.choose_color)
        color_row.addWidget(self.swatch)
        color_row.addWidget(color_button)
        color_row.addStretch()
        form.addRow("Schriftart", self.font_box)
        form.addRow("Schriftgröße", self.size_box)
        form.addRow("Hintergrund", color_row)
        layout.addLayout(form)
        layout.addWidget(make_label("Wirkt sofort auf alle Fenster.", "hint"))

        buttons = QtWidgets.QHBoxLayout()
        reset = QtWidgets.QPushButton("Zurücksetzen")
        cancel = QtWidgets.QPushButton("Abbrechen")
        apply = QtWidgets.QPushButton("Übernehmen")
        apply.setProperty("role", "primary")
        reset.clicked.connect(self.reset)
        cancel.clicked.connect(self.reject)
        apply.clicked.connect(self.accept)
        for button in (reset, cancel):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(apply)
        layout.addLayout(buttons)
        self._show_swatch()

    @property
    def family(self) -> str:
        return str(self.font_box.currentFont().family())

    @property
    def point_size(self) -> int:
        return POINT_SIZES[self.size_box.currentIndex()]

    def choose_color(self) -> None:
        start = QtGui.QColor(self.background or "#000000")
        color = QtWidgets.QColorDialog.getColor(start, self, "Hintergrundfarbe")
        if color.isValid():
            self.background = color.name()
            self._show_swatch()

    def reset(self) -> None:
        self.font_box.setCurrentFont(QtWidgets.QApplication.font())
        self.size_box.setCurrentIndex(POINT_SIZES.index(DEFAULT_POINT_SIZE))
        self.background = ""
        self._show_swatch()

    def _show_swatch(self) -> None:
        color = self.background or "transparent"
        self.swatch.setStyleSheet(f"background: {color};")
        self.swatch.setToolTip(self.background or "Voreinstellung des Farbschemas")


class PrototypeWindow(QtWidgets.QMainWindow):
    """Startfenster des Prototyps: Branchenmodule, Grundrechner und Ergebnisliste."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(TITLE)
        self.theme_name = DARK
        self.point_size = DEFAULT_POINT_SIZE
        self.font_family = ""
        self.background = ""

        central = QtWidgets.QWidget()
        central.setObjectName("centralwidget")
        layout = QtWidgets.QHBoxLayout(central)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(18)
        layout.addWidget(self._build_modules(), 5)
        self.calculator = CalculatorBody()
        layout.addWidget(self.calculator)
        layout.addWidget(self._build_history(), 4)
        self.setCentralWidget(central)

        self._build_menu()
        self._build_status()
        self.calculator.notice.connect(self.notice)
        self.calculator.theme_toggled.connect(self._toggle_theme)
        for days_ago, title, params, results in EXAMPLE_HISTORY:
            self.history.add_entry(date.today() - timedelta(days=days_ago), title, params, results)
        self._update_count()
        self.apply_style()
        self.resize(1366, 768)

    def _build_modules(self) -> QtWidgets.QWidget:
        box = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setDocumentMode(False)
        for module in MODULES:
            page = QtWidgets.QWidget()
            page_layout = QtWidgets.QVBoxLayout(page)
            page_layout.setContentsMargins(22, 22, 22, 22)
            page_layout.setSpacing(12)
            page_layout.addWidget(make_label("FUNKTIONEN", "section"))
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(12)
            columns = 1 if len(module.functions) <= 3 else 2
            for index, function in enumerate(module.functions):
                button = FunctionButton(function)
                button.clicked.connect(partial(self.run_function, module, function))
                grid.addWidget(button, index // columns, index % columns)
            page_layout.addLayout(grid)
            page_layout.addStretch()
            self.tabs.addTab(page, module.name)
        layout.addWidget(self.tabs)
        hint = make_label(
            "Prototyp: Durchgerechnet wird nur „Ratenkredit · Laufzeit vorgegeben“. "
            "Die übrigen Funktionen zeigen den Ablauf der Eingabe.",
            "hint",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return box

    def _build_history(self) -> QtWidgets.QWidget:
        box = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(make_label("ERGEBNISLISTE", "section"))
        self.history = HistoryList()
        layout.addWidget(self.history)
        return box

    def _build_menu(self) -> None:
        menu = self.menuBar()
        file_menu = menu.addMenu("Datei")
        file_menu.addAction("Ergebnisliste löschen …", self.ask_clear_history)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("Beenden", self.close)
        quit_action.setShortcut(QtGui.QKeySequence("Ctrl+Q"))
        view_menu = menu.addMenu("Ansicht")
        self.light_action = view_menu.addAction("Hell")
        self.light_action.setCheckable(True)
        self.light_action.toggled.connect(self._toggle_theme)
        view_menu.addAction("Darstellung …", self.edit_appearance)
        settings_menu = menu.addMenu("Einstellungen")
        settings_menu.addAction("Passwort ändern …", self.change_password)
        help_menu = menu.addMenu("?")
        help_menu.addAction("Über diesen Prototyp", self.show_about)

    def _build_status(self) -> None:
        status = self.statusBar()
        status.addPermanentWidget(make_label("PROTOTYP", "stamp"))
        modules = " · ".join(module.name for module in MODULES)
        status.addPermanentWidget(make_label(f"Kundenmodule: {modules} ({len(MODULES)} von 3)"))
        self.count_label = make_label("")
        status.addPermanentWidget(self.count_label)

    def _update_count(self) -> None:
        self.count_label.setText(f"Berechnungen: {self.history.entries}")

    def notice(self, text: str) -> None:
        self.statusBar().showMessage(text, 6000)

    def apply_style(self) -> None:
        """Setzt Farbschema und Darstellung für das Fenster und alle Dialoge."""
        self.setProperty("theme", self.theme_name)
        self.setStyleSheet(build_stylesheet(self.point_size, self.font_family, self.background))
        self.history.set_day_color(DAY_COLORS[self.theme_name])

    def set_theme(self, name: str) -> None:
        """Schaltet zwischen Hell und Dunkel um, Schalter und Menü bleiben gleich."""
        self.theme_name = name
        light = name == LIGHT
        for control in (self.light_action, self.calculator.theme_button):
            control.blockSignals(True)
            control.setChecked(light)
            control.blockSignals(False)
        self.apply_style()

    def _toggle_theme(self, light: bool) -> None:
        self.set_theme(LIGHT if light else DARK)

    def run_function(self, module: Module, function: Function) -> None:
        """Startet eine Branchenfunktion über das Eingabemodul."""
        dialog = InputDialog(module, function, self)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            self.notice("Abgebrochen – nichts in die Ergebnisliste übernommen.")
            return
        self.record(module, function, dialog.texts, dialog.numbers)

    def record(
        self, module: Module, function: Function, texts: list[str], numbers: list[float]
    ) -> None:
        """Trägt eine abgeschlossene Berechnung in die Ergebnisliste ein."""
        params = ", ".join(
            f"{text} {param.unit}".strip()
            for param, text in zip(function.params, texts, strict=True)
        )
        if function.key == DEMO_FUNCTION:
            instalment, last, interest = instalment_plan(numbers[0], numbers[1], int(numbers[2]))
            results: tuple[str, ...] = (
                f"Rate {format_euro(instalment)}",
                f"Schlussrate {format_euro(last)}",
                f"Zinsen gesamt {format_euro(interest)}",
            )
        else:
            results = ("Ergebnis folgt (Prototyp)",)
        self.history.add_entry(date.today(), f"{module.name} · {function.title}", params, results)
        self._update_count()
        self.notice("Berechnung in die Ergebnisliste übernommen.")

    def ask_clear_history(self) -> None:
        answer = QtWidgets.QMessageBox.question(
            self, "Ergebnisliste löschen", "Wirklich alle Einträge der Ergebnisliste löschen?"
        )
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.history.clear_entries()
            self._update_count()

    def edit_appearance(self) -> None:
        dialog = AppearanceDialog(self.font_family, self.point_size, self.background, self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.font_family = dialog.family
            self.point_size = dialog.point_size
            self.background = dialog.background
            self.apply_style()

    def change_password(self) -> None:
        QtWidgets.QMessageBox.information(
            self,
            "Passwort ändern",
            "Prototyp: Hier folgt der Dialog mit altem Passwort, neuem Passwort und "
            "Wiederholung. Die verschlüsselte Ergebnisliste ist noch nicht angebunden.",
        )

    def show_about(self) -> None:
        QtWidgets.QMessageBox.information(self, "Über diesen Prototyp", ABOUT_TEXT)


def main() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    load_fonts()
    window = PrototypeWindow()
    window.showMaximized()
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
