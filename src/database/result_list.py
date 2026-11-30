"""
Ergebnisliste (Soll-Klasse „Ergebnisliste“, /F20/, /M20/).

Speichert jede Berechnung mit Zeitstempel (UTC) in der verschlüsselten Datenbank
und liest sie wieder aus, die neueste zuerst. Solange die Liste gesperrt ist
(keine Verbindung), werden neue Einträge mit ihrer Uhrzeit vorgemerkt und beim
Öffnen nachgetragen. SQL zur Ergebnisliste gibt es nur hier; die Oberfläche
zeigt die Einträge nur an.

Der Bereich eines Eintrags (z. B. „Prozentrechner“) steht als Name in
``REF_BRANCHES``. Fehlt ein Name, wird er beim ersten Eintrag angelegt.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlcipher3 import dbapi2 as sqlite

from database.storage import (
    CalculationInputs,
    inputs_from_json,
    inputs_to_json,
    items_from_json,
    items_to_json,
)
from grundrechner.mod_calcbase import ResultItem

UNKNOWN_BRANCH = "Unbekannt"
STAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
SELECT_BRANCH = "SELECT ID FROM REF_BRANCHES WHERE BRANCH = ?;"
INSERT = (
    "INSERT INTO CALCULATIONS (calculation, result, branch_id, items, inputs, created_on) "
    "VALUES (?, ?, ?, ?, ?, ?);"
)


@dataclass(frozen=True)
class Entry:
    """
    Ein Eintrag der Ergebnisliste; ``created_on`` ist Ortszeit „JJJJ-MM-TT hh:mm:ss“.

    ``inputs`` sind die Eingaben einer Modulrechnung, mit denen sie sich erneut
    bearbeiten lässt; None beim Grundrechner und bei älteren Einträgen.
    """

    calculation: str
    result: str
    created_on: str
    branch: str
    items: tuple[ResultItem, ...] = ()
    inputs: CalculationInputs | None = None


@dataclass(frozen=True)
class _Pending:
    calculation: str
    result: str
    branch: str
    items: str | None
    inputs: str | None
    created_utc: str


def _utc_now() -> str:
    """Aktuelle UTC-Zeit als Zeitstempel-Text."""
    return datetime.now(UTC).strftime(STAMP_FORMAT)


class ResultList:
    """Ergebnisliste über einer geöffneten Datenbank, ohne Verbindung gesperrt."""

    def __init__(self, connection: sqlite.Connection | None = None) -> None:
        """Ergebnisliste mit optionaler Datenbankverbindung anlegen."""
        self.connection = connection
        self._pending: list[_Pending] = []
        self._branch_ids: dict[str, int] = {}

    @property
    def locked(self) -> bool:
        """True, solange die Ergebnisliste nicht mit dem Passwort geöffnet ist."""
        return self.connection is None

    @property
    def pending(self) -> list[tuple[str, str]]:
        """Vorgemerkte Einträge als (Berechnung, Ergebnis), älteste zuerst."""
        return [(entry.calculation, entry.result) for entry in self._pending]

    def open(self, connection: sqlite.Connection) -> None:
        """Verbindung übernehmen und vorgemerkte Einträge mit ihrer Uhrzeit nachtragen."""
        self.connection = connection
        self._branch_ids.clear()
        if not self._pending:
            return
        rows = [
            (
                entry.calculation,
                entry.result,
                self._branch_id(connection, entry.branch),
                entry.items,
                entry.inputs,
                entry.created_utc,
            )
            for entry in self._pending
        ]
        connection.executemany(INSERT, rows)
        connection.commit()
        self._pending.clear()

    def close(self) -> None:
        """Verbindung schließen; danach ist die Liste wieder gesperrt."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def add(
        self,
        calculation: str,
        result: str,
        branch: str,
        items: Sequence[ResultItem] = (),
        inputs: CalculationInputs | None = None,
    ) -> Entry:
        """
        Neuer Eintrag mit Zeitstempel (/M20/); gesperrt wird er vorgemerkt.

        ``items`` (Einzelwerte) landen als JSON in der Spalte ITEMS, ``inputs``
        (Eingaben einer Modulrechnung) in der Spalte INPUTS. Fehler der
        Datenbank werden weitergereicht.
        """
        stored = items_to_json(items) if items else None
        stored_inputs = None if inputs is None else inputs_to_json(inputs)
        pending = _Pending(calculation, result, branch, stored, stored_inputs, _utc_now())
        if self.connection is None:
            self._pending.append(pending)
        else:
            branch_id = self._branch_id(self.connection, branch)
            self.connection.execute(
                INSERT,
                (calculation, result, branch_id, stored, stored_inputs, pending.created_utc),
            )
            self.connection.commit()
        local = datetime.now().strftime(STAMP_FORMAT)
        kept = None if stored_inputs is None else inputs
        return Entry(calculation, result, local, branch, tuple(items), kept)

    def entries(self, result_length: int | None = None) -> list[Entry]:
        """
        Alle gespeicherten Einträge, der neueste zuerst; gesperrt keine.

        Mit ``result_length`` wird der Ergebnistext in der Datenbank gekürzt
        (lange Primzahllisten müssen für die Anzeige nicht ganz geladen werden).
        Einträge mit unbekanntem Bereich bleiben als „Unbekannt“ sichtbar.
        """
        if self.connection is None:
            return []
        rows = self.connection.execute(
            "SELECT c.calculation, substr(c.result, 1, COALESCE(?, length(c.result))), "
            "datetime(c.created_on, 'localtime'), COALESCE(b.branch, ?), c.items, c.inputs "
            "FROM CALCULATIONS c LEFT JOIN REF_BRANCHES b ON c.branch_id = b.id "
            "ORDER BY c.id DESC;",
            (result_length, UNKNOWN_BRANCH),
        ).fetchall()
        return [
            Entry(
                calculation,
                result,
                created_on,
                branch,
                items_from_json(items),
                inputs_from_json(inputs),
            )
            for calculation, result, created_on, branch, items, inputs in rows
        ]

    def last(self) -> tuple[str, str] | None:
        """(Berechnung, Ergebnis) des neuesten Eintrags, auch eines vorgemerkten."""
        if self.connection is None:
            return self.pending[-1] if self._pending else None
        row = self.connection.execute(
            "SELECT calculation, result FROM CALCULATIONS ORDER BY id DESC LIMIT 1;"
        ).fetchone()
        return None if row is None else (row[0], row[1])

    def count(self) -> int:
        """Gespeicherte Einträge; gesperrt die Zahl der vorgemerkten."""
        if self.connection is None:
            return len(self._pending)
        return int(self.connection.execute("SELECT COUNT(*) FROM CALCULATIONS;").fetchone()[0])

    def clear(self) -> None:
        """Alle gespeicherten Einträge löschen."""
        if self.connection is None:
            return
        self.connection.execute("DELETE FROM CALCULATIONS;")
        self.connection.commit()

    def _branch_id(self, connection: sqlite.Connection, branch: str) -> int:
        """ID eines Bereichsnamens in REF_BRANCHES; fehlt er, wird er angelegt."""
        if branch in self._branch_ids:
            return self._branch_ids[branch]
        row = connection.execute(SELECT_BRANCH, (branch,)).fetchone()
        if row is None:
            connection.execute("INSERT INTO REF_BRANCHES (BRANCH) VALUES (?);", (branch,))
            row = connection.execute(SELECT_BRANCH, (branch,)).fetchone()
        branch_id = int(row[0])
        self._branch_ids[branch] = branch_id
        return branch_id
