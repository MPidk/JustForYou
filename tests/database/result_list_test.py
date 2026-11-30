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
    def test_add_should_store_entry_with_branch_and_timestamp(self, results):
        entry = results.add("1+1", "2", "Grundrechner")
        assert entry.calculation == "1+1"
        assert entry.branch == "Grundrechner"
        assert len(entry.created_on) == 19
        stored = results.entries()
        gespeichert = [(e.calculation, e.result, e.branch) for e in stored]
        assert gespeichert == [("1+1", "2", "Grundrechner")]
        assert stored[0].created_on[:10] == entry.created_on[:10]
        assert results.count() == 1

    def test_entries_should_list_newest_first_with_items(self, results):
        items = (ResultItem("Rate", "1054,99 €", Decimal("1054.99")),)
        results.add("1+1", "2", "Grundrechner")
        results.add("Ratenkredit", "Rate 1054,99 €", "Kreditrechner", items)
        newest = results.entries()[0]
        assert newest.calculation == "Ratenkredit"
        assert newest.items == items

    def test_entries_should_shorten_long_results_on_request(self, results):
        results.add("Primzahlen", "2, 3, 5, 7", "Mathe-Rechner")
        assert results.entries(4)[0].result == "2, 3"
        assert results.entries()[0].result == "2, 3, 5, 7"

    def test_add_should_reuse_known_branch_name(self, results):
        results.add("1+1", "2", "Grundrechner")
        results.add("2+2", "4", "Grundrechner")
        results.add("3+3", "6", "Neu")
        rows = results.connection.execute("SELECT ID, BRANCH FROM REF_BRANCHES ORDER BY ID;")
        assert rows.fetchall() == [(1, "Grundrechner"), (2, "Neu")]

    def test_entries_should_keep_entry_of_unknown_branch(self, results):
        results.connection.execute(
            "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES ('7*6', '42', 99);"
        )
        assert results.entries()[0].branch == UNKNOWN_BRANCH

    def test_last_should_return_newest_entry_until_clear(self, results):
        assert results.last() is None
        results.add("1+1", "2", "Grundrechner")
        results.add("0,125", "1/8", "Grundrechner")
        assert results.last() == ("0,125", "1/8")
        results.clear()
        assert results.entries() == []
        assert results.count() == 0

    def test_open_should_take_connection_when_nothing_remembered(self):
        results = ResultList()
        results.open(open_connection())
        assert not results.locked
        assert results.entries() == []
        results.close()

    def test_close_should_lock_list_and_ignore_second_close(self):
        results = ResultList(open_connection())
        results.close()
        results.close()
        assert results.locked

    def test_add_should_reuse_branch_stored_before_reopening(self):
        connection = open_connection()
        results = ResultList(connection)
        results.add("1+1", "2", "Grundrechner")
        results.open(connection)
        results.add("2+2", "4", "Grundrechner")
        abfrage = "SELECT COUNT(*) FROM REF_BRANCHES WHERE BRANCH = 'Grundrechner';"
        assert connection.execute(abfrage).fetchone()[0] == 1
        results.close()

    def test_open_should_write_entries_remembered_while_locked(self):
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

    def test_add_should_store_inputs_for_reuse(self, results):
        entry = results.add("% dazu", "238", "Prozentrechner", inputs=PERCENT_INPUTS)
        assert entry.inputs == PERCENT_INPUTS
        results.add("1+1", "2", "Grundrechner")
        newest, oldest = results.entries()
        assert newest.inputs is None
        assert oldest.inputs == PERCENT_INPUTS

    def test_open_should_write_inputs_remembered_while_locked(self):
        results = ResultList()
        results.add("% dazu", "238", "Prozentrechner", inputs=PERCENT_INPUTS)
        results.open(open_connection())
        assert results.entries()[0].inputs == PERCENT_INPUTS
        results.close()

    def test_add_should_drop_inputs_that_cannot_be_stored(self, results):
        broken = CalculationInputs("mod_percent", "prozent_dazu", None, (Decimal("NaN"),))
        entry = results.add("% dazu", "?", "Prozentrechner", inputs=broken)
        assert entry.inputs is None
        assert results.entries()[0].inputs is None
