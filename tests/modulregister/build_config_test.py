"""Build-Konfiguration: Obergrenze der Branchenmodule je Kunde."""

from modulregister.build_config import MAX_BRANCH_MODULES


def test_build_config_is_valid():
    assert MAX_BRANCH_MODULES == 3
