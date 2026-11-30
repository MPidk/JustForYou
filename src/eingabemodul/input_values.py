"""Zahlen und Listen im Eingabefeld lesen und anzeigen (ohne Qt)."""

import re
from decimal import Decimal

from grundrechner.mod_calcbase import (
    ParameterDef,
    ValidationError,
    decode_code,
    format_number,
)

NUMBER = re.compile(r"-?(?:[0-9]+(?:,[0-9]*)?|,[0-9]+)(?:E[+-]?[0-9]+)?")
LIST_ENTRY = re.compile(r"[^,;\s]+")
LIST_SEPARATORS = ",; "


def parse_number(text: str) -> Decimal:
    """Liest eine Zahl mit deutschem Dezimalkomma; Punkt gilt ebenfalls als Komma."""
    cleaned = text.strip().replace(".", ",").replace("−", "-").replace("e", "E")
    if not cleaned:
        raise ValidationError("Bitte einen Wert eingeben.")
    if NUMBER.fullmatch(cleaned) is None:
        raise ValidationError(f"„{text.strip()}“ ist keine gültige Zahl.")
    return Decimal(cleaned.replace(",", "."))


def list_entries(text: str) -> list[tuple[int, str]]:
    """Einträge einer Liste wie „1, 2; 3 4“ mit ihrer Position im Text."""
    return [(match.start(), match.group()) for match in LIST_ENTRY.finditer(text)]


def parameter_title(parameter: ParameterDef) -> str:
    """Parametername mit Einheit, z. B. „Zinssatz (%)“."""
    if parameter.unit:
        return f"{parameter.name} ({parameter.unit})"
    return parameter.name


def format_value(parameter: ParameterDef, value: Decimal) -> str:
    """Eingegebener Wert so, wie ihn der Benutzer kennt: Auswahltext, Kürzel oder Zahl."""
    if parameter.search is not None:
        try:
            return decode_code(value)
        except ValidationError:
            return format_number(value)
    if parameter.choices and 0 <= int(value) < len(parameter.choices):
        return parameter.choices[int(value)]
    unit = f" {parameter.unit}" if parameter.unit else ""
    return f"{format_number(value)}{unit}"

