import sqlite3
from decimal import Decimal

import pytest

from database.result_list import UNKNOWN_BRANCH, ResultList
from database.storage import SCHEMA, CalculationInputs
from grundrechner.mod_calcbase import ResultItem


def open_connection():
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA)
    return connection


@pytest.fixture
def results():
    result_list = ResultList(open_connection())
    yield result_list
    result_list.close()


PERCENT_INPUTS = CalculationInputs(
    "mod_percent", "prozent_dazu", None, (Decimal("200"), Decimal("19"))
)


class ResultListTest:
    def test_add_stores_entry_with_branch_and_timestamp(self, results):
        entry = results.add("1+1", "2", "Grundrechner")
        assert entry.calculation == "1+1"
        assert entry.branch == "Grundrechner"
        assert len(entry.created_on) == 19
        stored = results.entries()
        gespeichert = [(e.calculation, e.result, e.branch) for e in stored]
        assert gespeichert == [("1+1", "2", "Grundrechner")]
        assert stored[0].created_on[:10] == entry.created_on[:10]
        assert results.count() == 1

    def test_entries_are_newest_first_and_keep_items(self, results):
        items = (ResultItem("Rate", "1054,99 €", Decimal("1054.99")),)
        results.add("1+1", "2", "Grundrechner")
        results.add("Ratenkredit", "Rate 1054,99 €", "Kreditrechner", items)
        newest = results.entries()[0]
        assert newest.calculation == "Ratenkredit"
        assert newest.items == items

    def test_long_results_can_be_shortened_in_the_query(self, results):
        results.add("Primzahlen", "2, 3, 5, 7", "Mathe-Rechner")
        assert results.entries(4)[0].result == "2, 3"
        assert results.entries()[0].result == "2, 3, 5, 7"

    def test_branch_names_are_reused(self, results):
        results.add("1+1", "2", "Grundrechner")
        results.add("2+2", "4", "Grundrechner")
        results.add("3+3", "6", "Neu")
        rows = results.connection.execute("SELECT ID, BRANCH FROM REF_BRANCHES ORDER BY ID;")
        assert rows.fetchall() == [(1, "Grundrechner"), (2, "Neu")]

    def test_unknown_branch_stays_visible(self, results):
        results.connection.execute(
            "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES ('7*6', '42', 99);"
        )
        assert results.entries()[0].branch == UNKNOWN_BRANCH

    def test_last_and_clear(self, results):
        assert results.last() is None
        results.add("1+1", "2", "Grundrechner")
        results.add("0,125", "1/8", "Grundrechner")
        assert results.last() == ("0,125", "1/8")
        results.clear()
        assert results.entries() == []
        assert results.count() == 0

    def test_locked_list_remembers_entries_until_opened(self):
        results = ResultList()
        assert results.locked
        results.add("1+1", "2", "Grundrechner")
        results.add("% dazu", "238", "Prozentrechner")
        assert results.entries() == []
        assert results.count() == 2
        assert results.pending == [("1+1", "2"), ("% dazu", "238")]
        assert results.last() == ("% dazu", "238")
        results.clear()
        assert results.count() == 2

        results.open(open_connection())
        assert not results.locked
        assert results.pending == []
        assert [entry.calculation for entry in results.entries()] == ["% dazu", "1+1"]
        assert [entry.branch for entry in results.entries()] == ["Prozentrechner", "Grundrechner"]
        results.close()
        assert results.locked
        assert results.connection is None

    def test_inputs_are_stored_and_read_back(self, results):
        entry = results.add("% dazu", "238", "Prozentrechner", inputs=PERCENT_INPUTS)
        assert entry.inputs == PERCENT_INPUTS
        results.add("1+1", "2", "Grundrechner")
        newest, oldest = results.entries()
        assert newest.inputs is None
        assert oldest.inputs == PERCENT_INPUTS

    def test_locked_list_keeps_inputs_until_opened(self):
        results = ResultList()
        results.add("% dazu", "238", "Prozentrechner", inputs=PERCENT_INPUTS)
        results.open(open_connection())
        assert results.entries()[0].inputs == PERCENT_INPUTS
        results.close()

    def test_inputs_that_cannot_be_stored_are_dropped(self, results):
        broken = CalculationInputs("mod_percent", "prozent_dazu", None, (Decimal("NaN"),))
        entry = results.add("% dazu", "?", "Prozentrechner", inputs=broken)
        assert entry.inputs is None
        assert results.entries()[0].inputs is None
