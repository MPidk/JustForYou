import json
import py_compile
import shutil
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import main
import pytest

from grundrechner.mod_calcbase import BranchModule
from modulregister import registry
from modulregister.build_config import MAX_BRANCH_MODULES
from modulregister.registry import (
    FAILURE_HINT,
    FAILURE_INTRO,
    MODULES_ENV,
    STATUS_ACTIVE,
    STATUS_BROKEN,
    STATUS_MISSING,
    STATUS_REASONS,
    ModuleSelectionError,
    ModuleSpec,
    all_branch_modules,
    check_module,
    development_mode,
    failure_message,
    import_all,
    known_modules,
    load_branch_modules,
    load_modules,
    module_keys,
    register_modules,
    registry_path,
    selected_keys,
    selection_limit,
    self_test,
)

SPEC_FILE = Path(__file__).resolve().parents[2] / "justforyou.spec"

PLAN_MODULES = {
    "mod_percent": "Prozentrechnung",
    "mod_credit": "Kreditberechnung",
    "mod_mathfunctions": "Mathematische Funktionen",
    "mod_grades": "Schule",
    "mod_it": "Informationstechnik",
    "mod_finance": "Finanzrechner",
}

GOOD = '''
from grundrechner.mod_calcbase import BranchFunction, BranchModule, FunctionResult


class FakeModule(BranchModule):
    key = "{key}"
    title = "{key}"

    def functions(self, mode=None):
        return (
            BranchFunction(
                "probe",
                "Probe",
                "",
                "",
                (),
                lambda values: FunctionResult("", "", {value}),
                example=((), 1),
            ),
        )


def branch_module():
    return FakeModule()
'''

SOURCES = {
    "mod_a": GOOD.format(key="mod_a", value=1),
    "mod_b": GOOD.format(key="mod_b", value=1),
    "mod_c": GOOD.format(key="mod_c", value=1),
    "mod_d": GOOD.format(key="mod_d", value=1),
    "mod_wrong": GOOD.format(key="mod_wrong", value=0),
    "mod_crash": "def branch_module():\n    raise RuntimeError('kaputt')\n",
    "mod_nofactory": "VALUE = 1\n",
    "mod_object": "def branch_module():\n    return object()\n",
    "mod_syntax": "def branch_module(:\n",
}
BROKEN_KEYS = ("mod_wrong", "mod_crash", "mod_nofactory", "mod_object", "mod_syntax")


def probe(module):
    return module.function("probe").run([]).value == 1


def crash(module):
    raise ZeroDivisionError


FAKE_SPECS = tuple(
    ModuleSpec(key, key.upper(), probe) for key in (*SOURCES, "mod_missing")
)


@pytest.fixture
def fake_package(tmp_path, monkeypatch):
    name = f"fake_modules_{uuid.uuid4().hex}"
    folder = tmp_path / name
    folder.mkdir()
    for key, source in SOURCES.items():
        (folder / f"{key}.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(registry, "PACKAGE", name)
    monkeypatch.delenv(MODULES_ENV, raising=False)
    yield name
    for module_name in [key for key in sys.modules if key.split(".")[0] == name]:
        del sys.modules[module_name]


@pytest.fixture
def source_mode(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)


@pytest.fixture
def frozen_build(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "JustForYou.exe"))


def read_rows(path):
    connection = sqlite3.connect(path)
    try:
        return dict(connection.execute("SELECT MODULE, STATUS FROM MODULES;").fetchall())
    finally:
        connection.close()


def write_rows(path, rows):
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.executemany(
                "INSERT OR REPLACE INTO MODULES VALUES (?, ?, ?, '2000-01-01');",
                [(key, key, status) for key, status in rows.items()],
            )
    finally:
        connection.close()


def test_registry_knows_all_six_plan_modules():
    assert {spec.key: spec.title for spec in known_modules()} == PLAN_MODULES
    assert [spec.key for spec in known_modules()] == list(PLAN_MODULES)


def test_build_config_is_valid():
    assert MAX_BRANCH_MODULES == 3


def test_selected_modules_are_loaded_in_configured_order(fake_package):
    modules = load_branch_modules(("mod_c", "mod_a"), FAKE_SPECS)
    assert list(modules) == ["mod_c", "mod_a"]
    assert all(isinstance(module, BranchModule) for module in modules.values())
    assert modules["mod_c"].key == "mod_c"


def test_unselected_modules_are_not_loaded(fake_package):
    assert list(load_branch_modules(("mod_b",), FAKE_SPECS)) == ["mod_b"]
    assert load_branch_modules((), FAKE_SPECS) == {}


def test_more_than_three_modules_are_rejected(fake_package, tmp_path):
    selection = ("mod_a", "mod_b", "mod_c", "mod_d")
    with pytest.raises(ModuleSelectionError, match="höchstens 3 Branchenmodule"):
        load_branch_modules(selection, FAKE_SPECS)
    with pytest.raises(ModuleSelectionError):
        register_modules(tmp_path / "modules.db", selection=selection, specs=FAKE_SPECS)
    assert not (tmp_path / "modules.db").exists()


def test_three_modules_are_allowed(fake_package):
    assert list(load_branch_modules(("mod_a", "mod_b", "mod_c"), FAKE_SPECS)) == [
        "mod_a",
        "mod_b",
        "mod_c",
    ]


def test_unknown_key_is_rejected(fake_package):
    with pytest.raises(ModuleSelectionError, match="Unbekannte .*: mod_gibt_es_nicht"):
        load_branch_modules(("mod_a", "mod_gibt_es_nicht"), FAKE_SPECS)


def test_duplicate_key_is_rejected(fake_package):
    with pytest.raises(ModuleSelectionError, match="Doppelt"):
        load_branch_modules(("mod_a", "mod_a"), FAKE_SPECS)


@pytest.mark.parametrize("key", BROKEN_KEYS)
def test_broken_module_is_skipped(fake_package, key):
    spec = next(spec for spec in FAKE_SPECS if spec.key == key)
    assert check_module(spec) == STATUS_BROKEN
    assert list(load_branch_modules(("mod_a", key), FAKE_SPECS)) == ["mod_a"]


def test_missing_module_is_skipped(fake_package):
    spec = next(spec for spec in FAKE_SPECS if spec.key == "mod_missing")
    assert check_module(spec) == STATUS_MISSING
    assert list(load_branch_modules(("mod_missing", "mod_b"), FAKE_SPECS)) == ["mod_b"]


def test_crashing_selftest_marks_module_broken(fake_package):
    assert check_module(ModuleSpec("mod_a", "A", crash)) == STATUS_BROKEN


def test_source_start_selects_all_six_modules_without_limit(source_mode, monkeypatch):
    monkeypatch.delenv(MODULES_ENV, raising=False)
    assert development_mode()
    assert selected_keys() == tuple(PLAN_MODULES)
    assert selection_limit() is None


def test_frozen_build_selects_the_delivered_module_files(fake_package, frozen_build, tmp_path):
    folder = tmp_path / fake_package
    for path in folder.glob("mod_*.py"):
        if path.stem not in ("mod_a", "mod_c"):
            path.unlink()
    (folder / "mod_c.py").rename(folder / "mod_c.pyc")
    (folder / "liesmich.txt").write_text("kein Modul", encoding="utf-8")

    assert not development_mode()
    assert module_keys() == ("mod_a", "mod_c")
    assert selection_limit() == MAX_BRANCH_MODULES == 3


def test_frozen_build_without_module_folder_has_no_modules(frozen_build, monkeypatch):
    monkeypatch.setattr(registry, "PACKAGE", "gibt_es_nicht")

    assert module_keys() == ()
    assert selected_keys() == ()


def test_environment_simulates_customer_with_limit(source_mode, monkeypatch):
    monkeypatch.setenv(MODULES_ENV, "mod_grades,mod_it")
    assert not development_mode()
    assert selected_keys() == ("mod_grades", "mod_it")
    assert selection_limit() == 3


def test_development_mode_loads_all_working_modules(fake_package, source_mode, tmp_path):
    expected = ["mod_a", "mod_b", "mod_c", "mod_d"]
    assert list(load_branch_modules(specs=FAKE_SPECS)) == expected
    statuses = register_modules(tmp_path / "modules.db", specs=FAKE_SPECS)
    assert list(statuses) == [spec.key for spec in FAKE_SPECS]
    assert [key for key, status in statuses.items() if status == STATUS_ACTIVE] == expected


def test_explicit_selection_keeps_limit_in_development_mode(fake_package, source_mode):
    assert development_mode()
    with pytest.raises(ModuleSelectionError, match="höchstens 3"):
        load_branch_modules(("mod_a", "mod_b", "mod_c", "mod_d"), FAKE_SPECS)


def test_environment_replaces_selection_in_source_mode(fake_package, source_mode, monkeypatch):
    monkeypatch.setenv(MODULES_ENV, " mod_d , mod_b,")
    assert selected_keys() == ("mod_d", "mod_b")
    assert list(load_branch_modules(specs=FAKE_SPECS)) == ["mod_d", "mod_b"]


def test_environment_is_checked_like_build_config(fake_package, source_mode, monkeypatch):
    monkeypatch.setenv(MODULES_ENV, "mod_a,mod_b,mod_c,mod_d")
    with pytest.raises(ModuleSelectionError):
        load_branch_modules(specs=FAKE_SPECS)


def test_environment_is_ignored_in_frozen_build(fake_package, frozen_build, monkeypatch, tmp_path):
    for path in (tmp_path / fake_package).glob("mod_*.py"):
        if path.stem != "mod_a":
            path.unlink()
    monkeypatch.setenv(MODULES_ENV, "mod_b,mod_c,mod_d")
    assert selected_keys() == ("mod_a",)
    assert list(load_branch_modules()) == ["mod_a"]


def test_registry_file_lies_next_to_exe(frozen_build, tmp_path):
    assert registry_path() == (tmp_path / "modules.db").resolve()


def test_register_writes_protocol_of_selected_modules(fake_package, tmp_path):
    path = tmp_path / "modules.db"
    statuses = register_modules(
        path, selection=("mod_a", "mod_wrong", "mod_missing"), specs=FAKE_SPECS
    )
    expected = {"mod_a": STATUS_ACTIVE, "mod_wrong": STATUS_BROKEN, "mod_missing": STATUS_MISSING}
    assert statuses == expected
    assert read_rows(path) == expected


def test_registering_again_replaces_old_protocol(fake_package, tmp_path):
    path = tmp_path / "modules.db"
    register_modules(path, selection=("mod_a", "mod_b"), specs=FAKE_SPECS)
    register_modules(path, selection=("mod_c",), specs=FAKE_SPECS)
    assert read_rows(path) == {"mod_c": STATUS_ACTIVE}


def test_registry_file_does_not_unlock_modules(fake_package, frozen_build, tmp_path):
    path = tmp_path / "modules.db"
    for module in (tmp_path / fake_package).glob("mod_*.py"):
        if module.stem != "mod_a":
            module.unlink()
    assert registry_path() == path.resolve()
    assert register_modules() == {"mod_a": STATUS_ACTIVE}

    write_rows(path, {"mod_b": STATUS_ACTIVE, "mod_c": STATUS_ACTIVE, "mod_d": STATUS_ACTIVE})
    assert list(load_branch_modules()) == ["mod_a"]

    path.write_bytes(b"manipuliert")
    assert list(load_branch_modules()) == ["mod_a"]

    path.unlink()
    assert list(load_branch_modules()) == ["mod_a"]
    assert not path.exists()


def test_registry_file_does_not_unlock_broken_module(fake_package, tmp_path):
    path = tmp_path / "modules.db"
    register_modules(path, selection=("mod_wrong",), specs=FAKE_SPECS)
    write_rows(path, {"mod_wrong": STATUS_ACTIVE})
    assert load_branch_modules(("mod_wrong",), FAKE_SPECS) == {}


def test_register_command_succeeds_when_all_active(monkeypatch, capsys):
    monkeypatch.setattr(main, "register_modules", lambda **_: {"mod_a": STATUS_ACTIVE})
    assert main.register() == 0
    assert "mod_a: aktiv" in capsys.readouterr().out


@pytest.mark.parametrize("status", [STATUS_BROKEN, STATUS_MISSING])
def test_register_command_fails_for_unusable_module(monkeypatch, capsys, status):
    monkeypatch.setattr(
        main, "register_modules", lambda **_: {"mod_a": STATUS_ACTIVE, "mod_b": status}
    )
    assert main.register() == 1
    assert f"mod_b: {status}" in capsys.readouterr().out


def test_register_command_reports_invalid_selection(monkeypatch, capsys):
    def invalid(**_):
        raise ModuleSelectionError("zu viele")

    monkeypatch.setattr(main, "register_modules", invalid)
    assert main.register() == 2
    assert "zu viele" in capsys.readouterr().out


def test_load_modules_reports_what_was_left_out(fake_package):
    loaded = load_modules(("mod_a", "mod_wrong", "mod_missing"), FAKE_SPECS)

    assert list(loaded.modules) == ["mod_a"]
    assert [(spec.key, status) for spec, status in loaded.failed] == [
        ("mod_wrong", STATUS_BROKEN),
        ("mod_missing", STATUS_MISSING),
    ]


def test_load_modules_without_problems_reports_nothing(fake_package):
    loaded = load_modules(("mod_b", "mod_a"), FAKE_SPECS)

    assert list(loaded.modules) == ["mod_b", "mod_a"]
    assert loaded.failed == ()


@pytest.mark.parametrize("key", BROKEN_KEYS)
def test_load_branch_modules_matches_load_modules(fake_package, key):
    selection = ("mod_c", key, "mod_a")

    loaded = load_modules(selection, FAKE_SPECS)

    assert list(load_branch_modules(selection, FAKE_SPECS)) == list(loaded.modules)
    assert [spec.key for spec, _status in loaded.failed] == [key]


def test_failure_message_names_module_and_reason():
    failed = (
        (ModuleSpec("mod_credit", "Kreditberechnung"), STATUS_BROKEN),
        (ModuleSpec("mod_it", "mod_it"), STATUS_MISSING),
    )

    message = failure_message(failed)

    assert message.splitlines() == [
        FAILURE_INTRO,
        f"• Kreditberechnung (mod_credit): {STATUS_REASONS[STATUS_BROKEN]}",
        f"• mod_it: {STATUS_REASONS[STATUS_MISSING]}",
        "",
        FAILURE_HINT,
    ]


def test_failure_message_is_empty_when_everything_loads():
    assert failure_message(()) == ""


@pytest.fixture
def warnings(monkeypatch):
    shown = []
    monkeypatch.setattr(
        main.QtWidgets.QMessageBox,
        "warning",
        lambda parent, title, text: shown.append((parent, title, text)),
    )
    return shown


def test_start_warns_about_modules_that_did_not_load(fake_package, warnings):
    loaded = load_modules(("mod_a", "mod_crash"), FAKE_SPECS)

    assert main.report_failed_modules(None, loaded.failed) is True
    assert warnings == [(None, "JustForYou", failure_message(loaded.failed))]
    assert "MOD_CRASH (mod_crash)" in warnings[0][2]


def test_start_stays_quiet_when_all_modules_load(fake_package, warnings):
    loaded = load_modules(("mod_a", "mod_b"), FAKE_SPECS)

    assert main.report_failed_modules(None, loaded.failed) is False
    assert warnings == []


def test_import_all_finds_all_six_module_files():
    assert set(import_all()) == set(PLAN_MODULES)


def test_real_modules_pass_their_selftest():
    assert {spec.key: check_module(spec) for spec in known_modules()} == dict.fromkeys(
        PLAN_MODULES, STATUS_ACTIVE
    )


def test_all_branch_modules_follow_the_contract():
    modules = all_branch_modules()
    assert set(modules) == set(PLAN_MODULES)
    assert all(isinstance(module, BranchModule) for module in modules.values())


def test_source_start_loads_all_six_real_modules(source_mode, monkeypatch):
    monkeypatch.delenv(MODULES_ENV, raising=False)
    assert list(load_branch_modules()) == list(PLAN_MODULES)


def test_chosen_but_undelivered_module_is_missing_in_exe(fake_package, frozen_build, tmp_path):
    for module in (tmp_path / fake_package).glob("mod_*.py"):
        if module.stem != "mod_a":
            module.unlink()

    loaded = load_modules(("mod_a", "mod_b"))

    assert list(loaded.modules) == ["mod_a"]
    assert [(spec.key, status) for spec, status in loaded.failed] == [("mod_b", STATUS_MISSING)]
    with pytest.raises(ModuleSelectionError, match="Unbekannte"):
        load_modules(("mod_a", "kein_modul"))


FROZEN_PROBE = """
import sys
sys.frozen = True
sys.executable = sys.argv[1]
sys.path.insert(0, sys.argv[2])
from modulregister.registry import load_modules, module_keys
loaded = load_modules()
print(",".join(module_keys()))
print(",".join(loaded.modules))
try:
    import branchenmodule.mod_grades
except ImportError:
    print("mod_grades fehlt")
"""


def test_exe_loads_only_delivered_compiled_modules(tmp_path):
    src = Path(__file__).resolve().parents[2] / "src"
    lib = tmp_path / "lib"
    for package in ("grundrechner", "modulregister"):
        shutil.copytree(src / package, lib / package, ignore=shutil.ignore_patterns("__pycache__"))
    pool = tmp_path / "app" / "branchenmodule"
    pool.mkdir(parents=True)
    for key in ("mod_percent", "mod_it"):
        py_compile.compile(
            str(src / "branchenmodule" / f"{key}.py"), cfile=str(pool / f"{key}.pyc"), doraise=True
        )
    probe = tmp_path / "probe.py"
    probe.write_text(FROZEN_PROBE, encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-I", "-S", str(probe), str(tmp_path / "app" / "x.exe"), str(lib)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )

    keys, loaded, missing = result.stdout.splitlines()
    assert keys == "mod_it,mod_percent"
    assert set(loaded.split(",")) == {"mod_it", "mod_percent"}
    assert missing == "mod_grades fehlt"


def test_exe_spec_builds_a_base_without_branch_modules(source_mode, monkeypatch, tmp_path):
    monkeypatch.delenv(MODULES_ENV, raising=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    calls = {}

    def recorder(name):
        def record(*_args, **kwargs):
            calls[name] = kwargs
            return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

        return record

    namespace = {
        "SPECPATH": str(SPEC_FILE.parent),
        "DISTPATH": str(tmp_path / "dist"),
        "__name__": "justforyou_spec",
    }
    namespace.update({name: recorder(name) for name in ("Analysis", "PYZ", "EXE", "COLLECT")})
    exec(compile(SPEC_FILE.read_text(encoding="utf-8"), str(SPEC_FILE), "exec"), namespace)

    analysis = calls["Analysis"]
    assert sorted(analysis["excludes"]) == sorted(f"branchenmodule.{key}" for key in PLAN_MODULES)
    hidden = analysis["hiddenimports"]
    assert not any(name.startswith("branchenmodule") for name in hidden)
    assert {"json", "urllib.request", "grundrechner.mod_calcbase"} <= set(hidden)
    pool = tmp_path / "dist" / "branchenmodule"
    assert sorted(path.stem for path in pool.glob("*.pyc")) == sorted(PLAN_MODULES)
    assert namespace["MODULE_POOL"] == sorted(f"{key}.pyc" for key in PLAN_MODULES)
    listing = json.loads((pool / "modules.json").read_text(encoding="utf-8"))["modules"]
    assert {item["key"]: item["title"] for item in listing} == PLAN_MODULES


NO_EXAMPLE = GOOD.replace("example=((), 1),", "")
WRONG_KEY = GOOD.format(key="anders", value=1)


@pytest.fixture
def extra_package(fake_package, tmp_path):
    folder = tmp_path / fake_package
    (folder / "mod_ohne.py").write_text(NO_EXAMPLE.format(key="mod_ohne", value=1), "utf-8")
    (folder / "mod_falsch.py").write_text(WRONG_KEY, encoding="utf-8")
    (folder / "hilfe.py").write_text("VALUE = 1\n", encoding="utf-8")
    return fake_package


def test_new_module_file_is_found_without_registration(extra_package):
    keys = [spec.key for spec in known_modules()]
    assert set(keys) == {*SOURCES, "mod_ohne", "mod_falsch"}
    assert "hilfe" not in keys
    assert keys.index("mod_a") < keys.index("mod_crash")
    assert list(load_branch_modules(("mod_a", "mod_b"))) == ["mod_a", "mod_b"]


def test_module_without_example_is_broken(extra_package):
    assert check_module(ModuleSpec("mod_ohne")) == STATUS_BROKEN


def test_module_key_must_match_file_name(extra_package):
    assert check_module(ModuleSpec("mod_falsch")) == STATUS_BROKEN


def test_self_test_checks_every_example():
    modules = all_branch_modules()
    assert all(self_test(module) for module in modules.values())
    percent = modules["mod_percent"]
    function = percent.function("prozent_dazu")
    broken = type(percent)()
    broken.functions = lambda mode=None: (
        function,
        type(function)(**{**function.__dict__, "example": ((200, 19), 239)}),
    )
    assert self_test(broken) is False


def test_every_real_function_without_network_has_an_example():
    for module in all_branch_modules().values():
        for function in module.all_functions():
            assert function.example is not None or function.background, function.key
