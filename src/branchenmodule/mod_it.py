"""Branchenmodul Informationstechnik: Dateigrößen, Zahlensysteme, Datenmengen (/F600/–/F620/)."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
    BranchFunction,
    BranchModule,
    FunctionResult,
    ParameterDef,
    ResultItem,
    ValidationError,
    format_number,
    round_significant,
)

BINARY_UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB", "ZiB", "YiB")
DECIMAL_UNITS = ("B", "kB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB")
DATA_UNITS = ("b", "B", "kB", "KiB", "MB", "MiB", "GB", "GiB", "TB", "TiB")
UNIT_FACTORS = {
    "b": Decimal("0.125"),
    "B": Decimal(1),
    "kB": Decimal(1000),
    "KiB": Decimal(1024),
    "MB": Decimal(1000**2),
    "MiB": Decimal(1024**2),
    "GB": Decimal(1000**3),
    "GiB": Decimal(1024**3),
    "TB": Decimal(1000**4),
    "TiB": Decimal(1024**4),
}
BITS_PER_BYTE = 8
UNIT_NAMES = {
    "b": "Bit",
    "B": "Byte",
    "kB": "Kilobyte",
    "KiB": "Kibibyte",
    "MB": "Megabyte",
    "MiB": "Mebibyte",
    "GB": "Gigabyte",
    "GiB": "Gibibyte",
    "TB": "Terabyte",
    "TiB": "Tebibyte",
}
AMOUNT_ROWS = ("B", "KiB", "MiB", "GiB", "TiB", "kB", "MB", "GB", "TB", "b")
NUMBER_SYSTEMS = (
    ("Binär (2)", 2, "Binärzahl"),
    ("Ternär (3)", 3, "Ternärzahl"),
    ("Oktal (8)", 8, "Oktalzahl"),
    ("Dezimal (10)", 10, "Dezimalzahl"),
)
SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
MAX_DIGITS = 15
MAX_NUMBER = 10**MAX_DIGITS - 1

FARBTIEFE = ParameterDef("Farbtiefe", unit="Bit", minimum=1, maximum=64, integer=True)
BREITE = ParameterDef("Breite", unit="px", minimum=1, maximum=1_000_000, integer=True)
HOEHE = ParameterDef("Höhe", unit="px", minimum=1, maximum=1_000_000, integer=True)
BILDRATE = ParameterDef(
    "Bildrate", unit="Bilder/s", minimum=0, minimum_exclusive=True, maximum=1000
)
DAUER = ParameterDef("Dauer", unit="s", minimum=0, minimum_exclusive=True, maximum=10_000_000)
QUELLSYSTEM = ParameterDef("Quellsystem", choices=tuple(system[0] for system in NUMBER_SYSTEMS))
ZAHL = ParameterDef("Zahl", minimum=0, maximum=MAX_NUMBER, integer=True)
DATENMENGE = ParameterDef("Wert", minimum=0, maximum=MAX_NUMBER)
EINHEIT = ParameterDef("Einheit", choices=DATA_UNITS)


def _whole(value: Decimal) -> bool:
    """True bei einer ganzen Zahl innerhalb der erlaubten Größe."""
    return value == value.to_integral_value() and abs(value) <= MAX_NUMBER


def format_grouped(value: Decimal) -> str:
    """Zahl mit Tausenderpunkten; ganze Zahlen exakt, sonst sechs signifikante Stellen."""
    text = str(int(value)) if _whole(value) else format_number(round_significant(value))
    if "E" in text:
        return text
    sign = ""
    if text.startswith("-"):
        sign = "-"
        text = text[1:]
    whole, comma, fraction = text.partition(",")
    return sign + _group_thousands(whole) + comma + fraction


def _group_thousands(digits: str) -> str:
    """Ziffern von hinten in Dreiergruppen mit Punkten, z. B. „1234567“ → „1.234.567“."""
    groups: list[str] = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return ".".join(groups)


def shown_value(value: Decimal) -> Decimal:
    """Zahlenwert so, wie ``format_grouped`` ihn anzeigt (für ``ResultItem.value``)."""
    if _whole(value):
        return value
    return round_significant(value)


def _scale(value: Decimal, factor: int, units: tuple[str, ...]) -> tuple[Decimal, str]:
    """Wert durch den Faktor teilen, bis die passende Einheit erreicht ist."""
    index = 0
    while value >= factor and index < len(units) - 1:
        value /= factor
        index += 1
    return value, units[index]


def _scaled(value: Decimal, factor: int, units: tuple[str, ...]) -> str:
    """Wert in der passenden Einheit als Text."""
    scaled, unit = _scale(value, factor, units)
    return f"{format_grouped(scaled)} {unit}"


def _amount(label: str, value: Decimal, unit: str) -> ResultItem:
    """Ergebniszeile mit gruppierter Zahl und Einheit."""
    return ResultItem(label, f"{format_grouped(value)} {unit}", shown_value(value))


def size_text(size: Decimal) -> str:
    """Bytezahl mit Binär- und Dezimalpräfix, z. B. „1.048.576 B; 1 MiB; 1,04858 MB“."""
    parts: list[str] = []
    for part in (
        f"{format_grouped(size)} B",
        _scaled(size, 1024, BINARY_UNITS),
        _scaled(size, 1000, DECIMAL_UNITS),
    ):
        if part not in parts:
            parts.append(part)
    return "; ".join(parts)


def size_items(size: Decimal) -> tuple[ResultItem, ...]:
    """Bytezahl, Wert mit passendem Binärpräfix und Wert mit passendem Dezimalpräfix."""
    return (
        _amount("Byte", size, "B"),
        _amount("Binärpräfix", *_scale(size, 1024, BINARY_UNITS)),
        _amount("Dezimalpräfix", *_scale(size, 1000, DECIMAL_UNITS)),
    )


def amount_items(size: Decimal) -> tuple[ResultItem, ...]:
    """Bytezahl in jeder Einheit, eine Zeile je Einheit (B, KiB … TiB, kB … TB, Bit)."""
    return tuple(_amount(UNIT_NAMES[unit], size / UNIT_FACTORS[unit], unit) for unit in AMOUNT_ROWS)


def digits_in_base(number: int, base: int) -> list[int]:
    """Ziffern von ``number`` zur Basis ``base`` durch wiederholte Division."""
    if number == 0:
        return [0]
    digits = []
    while number > 0:
        number, remainder = divmod(number, base)
        digits.append(remainder)
    digits.reverse()
    return digits


def read_in_base(typed: int, base: int) -> int:
    """Liest die eingetippte Ziffernfolge als Zahl zur Basis ``base`` (Horner-Schema)."""
    value = 0
    for digit in digits_in_base(typed, 10):
        if digit >= base:
            raise ValidationError(
                f"Die Ziffer {digit} gibt es im Zahlensystem zur Basis {base} nicht."
            )
        value = value * base + digit
    return value


def _in_base(number: int, base: int) -> str:
    """Zahl als Ziffern der Basis mit tiefgestellter Basis."""
    digits = "".join(DECIMAL_DIGITS[digit] for digit in digits_in_base(number, base))
    return digits + str(base).translate(SUBSCRIPTS)


def _image_size(values: Sequence[Decimal]) -> Decimal:
    """Größe in Byte: Produkt aller Werte geteilt durch 8 Bit."""
    size = Decimal(1)
    for value in values:
        size *= value
    return size / BITS_PER_BYTE


def _bilddateigroesse(values: Sequence[Decimal]) -> FunctionResult:
    """Dateigröße eines unkomprimierten Bilds aus Farbtiefe und Auflösung berechnen."""
    depth, width, height = (int(value) for value in values)
    size = _image_size(values)
    return FunctionResult(
        f"Bilddateigröße: {depth} Bit, {width} × {height} px",
        size_text(size),
        size,
        items=size_items(size),
    )


def _videodateigroesse(values: Sequence[Decimal]) -> FunctionResult:
    """Dateigröße eines unkomprimierten Videos aus Bild, Bildrate und Dauer berechnen."""
    depth, width, height = (int(value) for value in values[:3])
    fps, seconds = values[3], values[4]
    size = _image_size(values)
    return FunctionResult(
        f"Videodateigröße: {depth} Bit, {width} × {height} px, "
        f"{format_number(fps)} Bilder/s, {format_number(seconds)} s",
        size_text(size),
        size,
        items=size_items(size),
    )


def _adjust_number(
    index: int, values: Sequence[Decimal], parameter: ParameterDef
) -> ParameterDef:
    """Zahlenfeld an das gewählte Zahlensystem anpassen (Name, erlaubte Ziffern)."""
    if index != 1 or not values:
        return parameter
    choice = int(values[0])
    if not 0 <= choice < len(NUMBER_SYSTEMS):
        return parameter
    _label, base, name = NUMBER_SYSTEMS[choice]
    return replace(parameter, name=name, digits=DECIMAL_DIGITS[:base])


def _zahlensysteme(values: Sequence[Decimal]) -> FunctionResult:
    """Zahl aus dem gewählten System in alle Zahlensysteme umrechnen."""
    base = NUMBER_SYSTEMS[int(values[0])][1]
    typed = int(values[1])
    number = read_in_base(typed, base)
    items = tuple(
        ResultItem(label.partition(" ")[0], _in_base(number, system_base), Decimal(number))
        for label, system_base, _name in NUMBER_SYSTEMS
    )
    return FunctionResult(
        f"Zahlensysteme: {typed}{str(base).translate(SUBSCRIPTS)}",
        "; ".join(item.text for item in items),
        Decimal(number),
        items=items,
    )


def _datenmengen(values: Sequence[Decimal]) -> FunctionResult:
    """Datenmenge in Byte umrechnen und in allen Einheiten zeigen."""
    amount, unit = values[0], DATA_UNITS[int(values[1])]
    size = amount * UNIT_FACTORS[unit]
    return FunctionResult(
        f"Datenmengen: {format_number(amount)} {unit}",
        size_text(size),
        size,
        items=amount_items(size),
    )


FUNCTIONS = (
    BranchFunction(
        key="bilddateigroesse",
        title="Bilddateigröße",
        description="Speicherbedarf eines unkomprimierten Bildes",
        help_text=(
            "Ein unkomprimiertes Bild speichert für jedes Pixel so viele Bit, wie die "
            "Farbtiefe angibt. Größe in Byte gleich Farbtiefe mal Breite mal Höhe "
            "geteilt durch 8. Die Größe wird zusätzlich mit Binärpräfix (1 KiB = 1024 Byte) "
            "und Dezimalpräfix (1 kB = 1000 Byte) angezeigt."
        ),
        parameters=(FARBTIEFE, BREITE, HOEHE),
        compute=_bilddateigroesse,
        example=((24, 1920, 1080), 6_220_800),
    ),
    BranchFunction(
        key="videodateigroesse",
        title="Videodateigröße",
        description="Speicherbedarf eines unkomprimierten Videos",
        help_text=(
            "Ein unkomprimiertes Video besteht aus vielen Einzelbildern. Größe in Byte "
            "gleich Farbtiefe mal Breite mal Höhe mal Bildrate mal Dauer in Sekunden "
            "geteilt durch 8. Die Größe wird zusätzlich mit Binärpräfix (1 MiB = 1024² Byte) "
            "und Dezimalpräfix (1 MB = 1000² Byte) angezeigt."
        ),
        parameters=(FARBTIEFE, BREITE, HOEHE, BILDRATE, DAUER),
        compute=_videodateigroesse,
        example=((24, 1920, 1080, 25, 10), 1_555_200_000),
    ),
    BranchFunction(
        key="zahlensysteme",
        title="Zahlensysteme",
        description="Ganze Zahl in Binär, Ternär, Oktal und Dezimal umrechnen",
        help_text=(
            "Zuerst wird die Zahl mit dem Horner-Schema in eine Dezimalzahl umgerechnet: "
            "Ziffer für Ziffer wird der bisherige Wert mit der Basis multipliziert und die "
            "nächste Ziffer addiert. Für jedes Zielsystem wird die Zahl dann wiederholt "
            "durch dessen Basis geteilt; die Divisionsreste rückwärts gelesen sind die "
            "Ziffern. Beispiel: 10 dezimal = 1010₂ = 101₃ = 12₈."
        ),
        parameters=(QUELLSYSTEM, ZAHL),
        compute=_zahlensysteme,
        example=((0, 1010), 10),
        adjust=_adjust_number,
    ),
    BranchFunction(
        key="datenmengen",
        title="Datenmengen",
        description="Datenmenge in Byte, Binär- und Dezimalpräfixe umrechnen",
        help_text=(
            "Der Wert wird zuerst in Byte umgerechnet: 1 Byte sind 8 Bit, Dezimalpräfixe "
            "stehen für Potenzen von 1000 (1 kB = 1000 B), Binärpräfixe für Potenzen von "
            "1024 (1 KiB = 1024 B). Für die Anzeige wird die Bytezahl so oft durch 1024 "
            "bzw. 1000 geteilt, bis sie darunter liegt, und mit dem passenden Präfix "
            "angegeben. Beispiel: 1 MiB = 1.048.576 B = 1,04858 MB."
        ),
        parameters=(DATENMENGE, EINHEIT),
        compute=_datenmengen,
        example=((1, DATA_UNITS.index("MiB")), 1024**2),
    ),
)


class ITModule(BranchModule):
    """Informationstechnik: Bild-/Videogröße, Zahlensysteme und Datenmengen."""

    key = "mod_it"
    title = "Informationstechnik"
    history_name = "IT-Rechner"
    order = 50

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        return FUNCTIONS


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``ITModule``."""
    return ITModule()
