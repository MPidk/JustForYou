"""Schichtregeln aus docs/architektur.md und /M140/ als Test."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
CORE_PACKAGES = ("grundrechner", "branchenmodule", "database", "modulregister", "auslieferung")
CALCULATION_PACKAGES = ("grundrechner", "branchenmodule")
MATH_LIBRARIES = {"math", "cmath", "statistics", "numpy", "scipy", "fractions"}


def imported_roots(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def files_of(packages):
    return [path for package in packages for path in sorted((SRC / package).glob("*.py"))]


@pytest.mark.parametrize("path", files_of(CALCULATION_PACKAGES), ids=lambda p: p.name)
def test_calculation_uses_no_math_library(path):
    assert imported_roots(path).isdisjoint(MATH_LIBRARIES)


@pytest.mark.parametrize("path", files_of(CORE_PACKAGES), ids=lambda p: p.name)
def test_core_packages_do_not_import_qt(path):
    assert "PyQt6" not in imported_roots(path)
