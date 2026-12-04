"""
Lieferkonfiguration ``lieferung.json``, ohne Qt (auch für den Konfigurator).

Unser Kunde stellt im Konfigurator für seine Endkunden ein, welche
Branchenmodule (höchstens ``MAX_BRANCH_MODULES``) und Farbschemata (höchstens
``MAX_SCHEMES``) sie erhalten und mit welchem Passwort die Ergebnisliste
geschützt ist. Der Installer legt diese Datei neben die .exe. Das Passwort
steht nur als PBKDF2-Hash mit Salz darin; ändern lässt es sich beim Endkunden
nicht.

Ohne Datei (Start aus dem Quellcode, ältere .exe) verhält sich das Programm wie
bisher. Im Quellcode lässt sich eine Lieferung mit der Umgebungsvariable
``JFY_LIEFERUNG`` (Pfad zur Datei) nachstellen.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from auslieferung.schemes import ColorScheme, custom_scheme, resolve_schemes
from modulregister.build_config import MAX_BRANCH_MODULES

DELIVERY_FILE = "lieferung.json"
DELIVERY_ENV = "JFY_LIEFERUNG"
FORMAT_VERSION = 1
ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SALT_BYTES = 16
MODULE_PREFIX = "mod_"


class DeliveryError(ValueError):
    """Die Lieferkonfiguration fehlt, ist unlesbar oder enthält ungültige Werte."""


@dataclass(frozen=True)
class PasswordHash:
    """Passwort als PBKDF2-SHA256-Hash: Salz und Hash als Hex-Text, dazu die Iterationen."""

    salt: str
    digest: str
    iterations: int = ITERATIONS

    def matches(self, password: str) -> bool:
        """True, wenn ``password`` zu diesem Hash passt (Vergleich in konstanter Zeit)."""
        candidate = _derive(password, bytes.fromhex(self.salt), self.iterations)
        return hmac.compare_digest(candidate, self.digest)

    def to_json(self) -> dict[str, Any]:
        """Eintrag ``password`` der Lieferdatei."""
        return {
            "algorithm": ALGORITHM,
            "iterations": self.iterations,
            "salt": self.salt,
            "hash": self.digest,
        }

    @classmethod
    def from_json(cls, data: object) -> "PasswordHash":
        """Prüft dict, Verfahren, Iterationen int ≥ 1 (kein bool), Salz/Hash als Hex."""
        if not isinstance(data, dict):
            raise DeliveryError("Der Eintrag „password“ fehlt oder ist kein Objekt.")
        if data.get("algorithm") != ALGORITHM:
            raise DeliveryError(f"Unbekanntes Passwortverfahren: {data.get('algorithm')!r}.")
        iterations = data.get("iterations")
        if not isinstance(iterations, int) or isinstance(iterations, bool) or iterations < 1:
            raise DeliveryError("Die Zahl der Iterationen des Passworts ist ungültig.")
        salt, digest = data.get("salt"), data.get("hash")
        if not (_is_hex(salt) and _is_hex(digest)):
            raise DeliveryError("Salz und Hash des Passworts müssen Hex-Text sein.")
        return cls(str(salt), str(digest), iterations)


def _derive(password: str, salt: bytes, iterations: int) -> str:
    """Passwort mit PBKDF2-SHA256 und Salz zu einem Hex-Hash ableiten."""
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()


def _is_hex(value: object) -> bool:
    """True, wenn der Wert ein nicht leerer, gültiger Hex-Text ist."""
    if not isinstance(value, str) or not value or len(value) % 2:
        return False
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def hash_password(
    password: str, salt: bytes | None = None, iterations: int = ITERATIONS
) -> PasswordHash:
    """Hash für ``password`` mit neuem Zufallssalz (oder ``salt``, z. B. in Tests)."""
    salt = secrets.token_bytes(SALT_BYTES) if salt is None else salt
    return PasswordHash(salt.hex(), _derive(password, salt, iterations), iterations)


def _keys(data: dict[str, Any], name: str) -> tuple[str, ...]:
    """Eintrag als Tupel von Texten lesen; sonst DeliveryError."""
    value = data.get(name)
    if not isinstance(value, list) or not all(isinstance(key, str) for key in value):
        raise DeliveryError(f"Der Eintrag „{name}“ muss eine Liste von Texten sein.")
    return tuple(value)


def checked_modules(modules: Sequence[str]) -> tuple[str, ...]:
    """
    Modulauswahl der Lieferung: 1 bis ``MAX_BRANCH_MODULES``, keine doppelt.

    Ob es die Module gibt, prüft beim Start das Modulregister.
    """
    keys = tuple(modules)
    if not 1 <= len(keys) <= MAX_BRANCH_MODULES:
        raise DeliveryError(
            f"Es sind 1 bis {MAX_BRANCH_MODULES} Branchenmodule erlaubt, nicht {len(keys)}."
        )
    if len(set(keys)) != len(keys):
        raise DeliveryError("Ein Branchenmodul ist doppelt gewählt.")
    wrong = [key for key in keys if not key.startswith(MODULE_PREFIX)]
    if wrong:
        raise DeliveryError(f"Ungültige Modulnamen: {', '.join(wrong)}.")
    return keys


def checked_schemes(
    schemes: Sequence[str], custom: Sequence[ColorScheme] = ()
) -> tuple[ColorScheme, ...]:
    """
    Farbschemata der Lieferung in ihrer Reihenfolge.

    Ein Schlüssel nennt eine Vorlage oder eines der eigenen Schemata ``custom``;
    1 bis ``MAX_SCHEMES``, keines doppelt.
    """
    own = {scheme.key: scheme for scheme in custom}
    try:
        return resolve_schemes([own.get(key, key) for key in schemes])
    except ValueError as error:
        raise DeliveryError(str(error)) from error


def scheme_to_json(scheme: ColorScheme) -> dict[str, str]:
    """Eigenes Farbschema für ``custom_schemes`` in der Lieferdatei."""
    return {
        "key": scheme.key,
        "title": scheme.title,
        "dark_background": scheme.dark_background,
        "dark_accent": scheme.dark_accent,
        "light_background": scheme.light_background,
        "light_accent": scheme.light_accent,
    }


def scheme_from_json(data: object) -> ColorScheme:
    """Eigenes Farbschema aus der Lieferdatei prüfen und lesen."""
    fields = ("key", "title", "dark_background", "dark_accent", "light_background", "light_accent")
    if not isinstance(data, dict) or not all(isinstance(data.get(name), str) for name in fields):
        raise DeliveryError("Ein Eintrag in „custom_schemes“ ist unvollständig.")
    try:
        return custom_scheme(*(str(data[name]) for name in fields))
    except ValueError as error:
        raise DeliveryError(str(error)) from error


@dataclass(frozen=True)
class Delivery:
    """Was ein Endkunde erhält: Branchenmodule, Farbschemata und das Passwort als Hash."""

    modules: tuple[str, ...]
    schemes: tuple[str, ...]
    password: PasswordHash
    custom: tuple[ColorScheme, ...] = ()

    def __post_init__(self) -> None:
        """Eine Lieferung mit ungültiger Auswahl entsteht gar nicht erst."""
        checked_modules(self.modules)
        checked_schemes(self.schemes, self.custom)

    def color_schemes(self) -> tuple[ColorScheme, ...]:
        """Die freigegebenen Farbschemata (Vorlagen und eigene) in ihrer Reihenfolge."""
        return checked_schemes(self.schemes, self.custom)

    def to_json(self) -> dict[str, Any]:
        """Inhalt von ``lieferung.json`` (``custom_schemes`` nur, wenn es eigene gibt)."""
        data: dict[str, Any] = {
            "format": FORMAT_VERSION,
            "modules": list(self.modules),
            "color_schemes": list(self.schemes),
            "password": self.password.to_json(),
        }
        if self.custom:
            data["custom_schemes"] = [scheme_to_json(scheme) for scheme in self.custom]
        return data

    @classmethod
    def from_json(cls, data: object) -> "Delivery":
        """Inhalt von ``lieferung.json`` prüfen und lesen."""
        if not isinstance(data, dict):
            raise DeliveryError("Die Lieferkonfiguration ist kein JSON-Objekt.")
        if data.get("format") != FORMAT_VERSION:
            raise DeliveryError(
                f"Unbekannte Version der Lieferkonfiguration: {data.get('format')!r}."
            )
        custom = data.get("custom_schemes", [])
        if not isinstance(custom, list):
            raise DeliveryError("Der Eintrag „custom_schemes“ muss eine Liste sein.")
        return cls(
            _keys(data, "modules"),
            _keys(data, "color_schemes"),
            PasswordHash.from_json(data.get("password")),
            tuple(scheme_from_json(item) for item in custom),
        )


def is_frozen() -> bool:
    """True in der mit PyInstaller gebauten .exe."""
    return bool(getattr(sys, "frozen", False))


def delivery_path() -> Path | None:
    """
    Wo die Lieferkonfiguration gesucht wird.

    ``JFY_LIEFERUNG`` hat Vorrang (nachgestellte Lieferung), sonst in der .exe
    die Datei neben der .exe. Im Quellcode ohne Umgebungsvariable: None.
    """
    configured = os.environ.get(DELIVERY_ENV)
    if configured:
        return Path(configured)
    if is_frozen():
        return Path(sys.executable).resolve().parent / DELIVERY_FILE
    return None


def load_delivery(path: Path | None = None) -> Delivery | None:
    """
    Pfad: Argument oder delivery_path(); json.loads, from_json; Fehlen nur bei Vorgabe ein Fehler.

    Ohne ``path`` gilt ``delivery_path()``. None, wenn es keine Lieferung gibt
    (Quellcode, oder .exe ohne Datei). Eine über ``JFY_LIEFERUNG`` genannte,
    aber fehlende Datei und jede unlesbare Datei sind ein ``DeliveryError``.
    """
    explicit = path is not None or bool(os.environ.get(DELIVERY_ENV))
    path = path or delivery_path()
    if path is None:
        return None
    if not path.is_file():
        if explicit:
            raise DeliveryError(f"Die Lieferkonfiguration {path} fehlt.")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DeliveryError(f"Die Lieferkonfiguration {path} ist unlesbar: {error}") from error
    return Delivery.from_json(data)


def save_delivery(delivery: Delivery, path: Path) -> None:
    """Lieferkonfiguration als ``lieferung.json`` schreiben (Konfigurator, Tests)."""
    text = json.dumps(delivery.to_json(), ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
