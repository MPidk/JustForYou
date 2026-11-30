import json

import pytest

from auslieferung import delivery as delivery_module
from auslieferung.delivery import (
    ALGORITHM,
    DELIVERY_ENV,
    DELIVERY_FILE,
    Delivery,
    DeliveryError,
    delivery_path,
    hash_password,
    load_delivery,
    save_delivery,
)
from auslieferung.schemes import custom_scheme

PASSWORD = "Kunde-2026"
FAST = 1_000
MODULES = ("mod_percent", "mod_credit")
SCHEMES = ("blau", "orange")


def fast_hash(password=PASSWORD):
    return hash_password(password, iterations=FAST)


def make_delivery(modules=MODULES, schemes=SCHEMES, password=PASSWORD):
    return Delivery(tuple(modules), tuple(schemes), fast_hash(password))


@pytest.fixture
def written(tmp_path):
    path = tmp_path / DELIVERY_FILE
    save_delivery(make_delivery(), path)
    return path


def change(path, **changes):
    data = json.loads(path.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if key.startswith("password_"):
            data["password"][key.removeprefix("password_")] = value
        else:
            data[key] = value
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize("content", ["kein json", "[1, 2]", ""])
def test_load_delivery_throws_delivery_error_when_file_unreadable(tmp_path, content):
    path = tmp_path / DELIVERY_FILE
    path.write_text(content, encoding="utf-8")

    with pytest.raises(DeliveryError):
        load_delivery(path)


def test_load_delivery_should_return_none_when_started_from_source(monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)

    assert delivery_path() is None
    assert load_delivery() is None


def test_load_delivery_should_return_none_in_exe_without_delivery_file(tmp_path, monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)
    monkeypatch.setattr(delivery_module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(delivery_module.sys, "executable", str(tmp_path / "JustForYou.exe"))

    assert delivery_path() == tmp_path.resolve() / DELIVERY_FILE
    assert load_delivery() is None


def test_load_delivery_should_read_file_next_to_exe(written, monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)
    monkeypatch.setattr(delivery_module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(delivery_module.sys, "executable", str(written.with_name("x.exe")))

    assert load_delivery().modules == MODULES


def test_load_delivery_should_read_file_named_in_environment(written, monkeypatch):
    monkeypatch.setenv(DELIVERY_ENV, str(written))

    assert load_delivery().schemes == SCHEMES


def test_load_delivery_throws_delivery_error_when_environment_file_missing(tmp_path, monkeypatch):
    monkeypatch.setenv(DELIVERY_ENV, str(tmp_path / "fehlt.json"))

    with pytest.raises(DeliveryError, match="fehlt"):
        load_delivery()


def own_scheme():
    return custom_scheme("eigen_1", "Firmenfarben", "#101820", "#00C2A8", "#FAFAFA", "#007A6C")


class PasswordHashTest:
    def test_matches_should_accept_only_own_password(self):
        stored = fast_hash()

        assert stored.matches(PASSWORD)
        assert not stored.matches("kunde-2026")
        assert not stored.matches("")
        assert PASSWORD not in stored.digest

    def test_hash_password_should_use_new_salt_each_time(self):
        first, second = fast_hash(), fast_hash()

        assert first.salt != second.salt
        assert first.digest != second.digest

    def test_hash_password_should_be_reproducible_with_fixed_salt(self):
        salt = bytes(range(16))

        assert hash_password(PASSWORD, salt, FAST) == hash_password(PASSWORD, salt, FAST)

    def test_hash_password_should_use_at_least_600000_iterations(self):
        assert delivery_module.ITERATIONS >= 600_000


class DeliveryTest:
    def test_save_and_load_should_keep_delivery(self, written):
        loaded = load_delivery(written)

        assert loaded.modules == MODULES
        assert loaded.schemes == SCHEMES
        assert loaded.password.matches(PASSWORD)

    def test_save_should_store_password_only_as_hash(self, written):
        text = written.read_text(encoding="utf-8")
        data = json.loads(text)

        assert PASSWORD not in text
        assert data["format"] == 1
        assert data["password"]["algorithm"] == ALGORITHM
        assert set(data) == {"format", "modules", "color_schemes", "password"}

    @pytest.mark.parametrize(
        ("modules", "schemes", "message"),
        [
            ((), SCHEMES, "1 bis 3 Branchenmodule"),
            (("mod_a", "mod_b", "mod_c", "mod_d"), SCHEMES, "1 bis 3 Branchenmodule"),
            (("mod_percent", "mod_percent"), SCHEMES, "doppelt"),
            (("percent",), SCHEMES, "Ungültige Modulnamen"),
            (MODULES, (), "1 bis 4"),
            (MODULES, ("orange", "blau", "gruen", "rot", "pink"), "1 bis 4"),
            (MODULES, ("lila",), "Unbekannte Farbschemata"),
        ],
    )
    def test_init_throws_delivery_error_when_selection_invalid(self, modules, schemes, message):
        with pytest.raises(DeliveryError, match=message):
            make_delivery(modules, schemes)

    @pytest.mark.parametrize(
        ("changes", "message"),
        [
            ({"format": 2}, "Version"),
            ({"modules": "mod_percent"}, "Liste von Texten"),
            ({"color_schemes": [1, 2]}, "Liste von Texten"),
            ({"password": "Kunde-2026"}, "„password“"),
            ({"password_algorithm": "md5"}, "Passwortverfahren"),
            ({"password_iterations": 0}, "Iterationen"),
            ({"password_iterations": True}, "Iterationen"),
            ({"password_salt": "xyz"}, "Hex-Text"),
            ({"password_salt": "zz"}, "Hex-Text"),
            ({"password_hash": ""}, "Hex-Text"),
        ],
    )
    def test_from_json_throws_delivery_error_when_file_broken(self, written, changes, message):
        change(written, **changes)

        with pytest.raises(DeliveryError, match=message):
            load_delivery(written)

    def test_save_and_load_should_keep_custom_schemes(self, tmp_path):
        path = tmp_path / DELIVERY_FILE
        delivery = Delivery(MODULES, ("eigen_1", "blau"), fast_hash(), (own_scheme(),))
        save_delivery(delivery, path)

        data = json.loads(path.read_text(encoding="utf-8"))
        loaded = load_delivery(path)

        assert data["custom_schemes"][0]["dark_accent"] == "#00C2A8"
        assert loaded.custom == (own_scheme(),)
        assert [scheme.key for scheme in loaded.color_schemes()] == ["eigen_1", "blau"]

    def test_to_json_should_keep_old_format_without_custom_schemes(self, written):
        assert "custom_schemes" not in json.loads(written.read_text(encoding="utf-8"))

    def test_init_throws_delivery_error_when_custom_scheme_unknown(self):
        with pytest.raises(DeliveryError, match="Unbekannte Farbschemata: eigen_2"):
            Delivery(MODULES, ("eigen_2",), fast_hash(), (own_scheme(),))

    @pytest.mark.parametrize(
        ("custom", "message"),
        [
            ("kaputt", "Liste"),
            ([{"key": "eigen_1"}], "unvollständig"),
            ([{"key": "eigen_1", "title": "X", "dark_background": "#000000",
               "dark_accent": "#050505", "light_background": "#FFFFFF",
               "light_accent": "#000000"}], "Kontrast"),
        ],
    )
    def test_from_json_throws_delivery_error_when_custom_schemes_broken(
        self, written, custom, message
    ):
        change(written, custom_schemes=custom)

        with pytest.raises(DeliveryError, match=message):
            load_delivery(written)
