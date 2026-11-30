import main
import pytest

from auslieferung.delivery import (
    DELIVERY_ENV,
    DELIVERY_FILE,
    Delivery,
    hash_password,
    save_delivery,
)
from modulregister.registry import (
    STATUS_ACTIVE,
    STATUS_BROKEN,
    STATUS_MISSING,
    ModuleSelectionError,
)

MODULES = ("mod_percent", "mod_credit")


@pytest.fixture
def registered(monkeypatch):
    calls = []

    def fake_register(path=None, *, selection=None, specs=None):
        calls.append(selection)
        return dict.fromkeys(selection or ("mod_percent",), "aktiv")

    monkeypatch.setattr(main, "register_modules", fake_register)
    return calls


def test_register_should_return_0_when_all_modules_active(monkeypatch, capsys):
    monkeypatch.setattr(main, "register_modules", lambda **_: {"mod_a": STATUS_ACTIVE})
    assert main.register() == 0
    assert "mod_a: aktiv" in capsys.readouterr().out


@pytest.mark.parametrize("status", [STATUS_BROKEN, STATUS_MISSING])
def test_register_should_return_1_when_module_unusable(monkeypatch, capsys, status):
    monkeypatch.setattr(
        main, "register_modules", lambda **_: {"mod_a": STATUS_ACTIVE, "mod_b": status}
    )
    assert main.register() == 1
    assert f"mod_b: {status}" in capsys.readouterr().out


def test_register_should_return_2_when_selection_invalid(monkeypatch, capsys):
    def invalid(**_):
        raise ModuleSelectionError("zu viele")

    monkeypatch.setattr(main, "register_modules", invalid)
    assert main.register() == 2
    assert "zu viele" in capsys.readouterr().out


def test_register_should_use_modules_of_delivery(tmp_path, monkeypatch, registered):
    path = tmp_path / DELIVERY_FILE
    password = hash_password("Kunde-2026", iterations=1_000)
    save_delivery(Delivery(MODULES, ("blau",), password), path)
    monkeypatch.setenv(DELIVERY_ENV, str(path))

    assert main.register() == 0
    assert registered == [MODULES]


def test_register_should_keep_configured_selection_without_delivery(monkeypatch, registered):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)

    assert main.register() == 0
    assert registered == [None]


def test_register_should_return_2_when_delivery_broken(tmp_path, monkeypatch, registered, capsys):
    path = tmp_path / DELIVERY_FILE
    path.write_text("kaputt", encoding="utf-8")
    monkeypatch.setenv(DELIVERY_ENV, str(path))

    assert main.register() == 2
    assert "Ungültige Lieferkonfiguration" in capsys.readouterr().out
    assert registered == []
