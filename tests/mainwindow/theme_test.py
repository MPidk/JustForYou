import re

import pytest

from auslieferung.schemes import DARK, LIGHT, SCHEMES, key_colors
from mainwindow import theme
from mainwindow.appearance_dialog import Appearance

ORANGE = SCHEMES[0]
ORIGINAL_ORANGE = (
    "#FF9F0A", "#FFC870", "#E08600", "#FFD48F", "#FFB340", "#E89512",
    "#FF9500", "#FFC266", "#E08300", "#CC7700", "#9A5200",
)
PLACEHOLDER = re.compile(r"@[A-Z_]+@")
COMMENT = re.compile(r"/\*.*?\*/", re.S)


def rules(sheet):
    return COMMENT.sub("", sheet)


@pytest.mark.parametrize("scheme", SCHEMES, ids=lambda scheme: scheme.key)
@pytest.mark.parametrize("name", [DARK, LIGHT])
def test_rules_should_fill_every_placeholder(scheme, name):
    sheet = rules(theme.stylesheet(Appearance("Arial", 10, scheme.key), scheme, name))

    assert PLACEHOLDER.findall(sheet) == []


def test_template_should_contain_no_fixed_orange():
    template = rules(theme.STYLE_FILE.read_text(encoding="utf-8")).upper()

    assert [color for color in ORIGINAL_ORANGE if color in template] == []


@pytest.mark.parametrize("scheme", SCHEMES[1:], ids=lambda scheme: scheme.key)
def test_rules_should_contain_no_orange_for_other_schemes(scheme):
    sheet = rules(theme.stylesheet(Appearance("Arial", 10, scheme.key), scheme, DARK))

    assert [color for color in ORIGINAL_ORANGE if color in sheet] == []
    assert key_colors(scheme.dark_accent).top in sheet
    assert key_colors(scheme.light_accent).border in sheet


def test_rules_should_keep_key_colors_of_orange_scheme():
    sheet = theme.stylesheet(Appearance("Arial", 10), ORANGE, DARK)

    assert "stop:0.55 #FF9F0A" in sheet
    assert "stop:0.55 #FF9500" in sheet
    assert 'QLabel[role="section"] { color: #FF9F0A;' in sheet
    assert "QMenu::item:selected { background: #FF9F0A; color: #000000; }" in sheet


@pytest.mark.parametrize("name", [DARK, LIGHT])
def test_rules_should_take_window_background_from_scheme(name):
    scheme = SCHEMES[-1]
    sheet = theme.stylesheet(Appearance("Arial", 10, scheme.key), scheme, name)

    assert f"QMainWindow[theme=\"light\"] QDialog {{ background: {scheme.background(name)}; }}" in (
        " ".join(sheet.split())
    )


def test_accent_for_should_keep_readable_accent():
    assert theme.accent_for("#000000", "#FF9F0A") == "#FF9F0A"


def test_accent_for_should_darken_unreadable_accent():
    readable = key_colors("#FF9500").readable

    assert theme.accent_for("#F2F2F2", "#FF9500") == readable


def test_accent_for_should_fall_back_to_black_or_white():
    assert theme.accent_for("#FF9500", "#FF9500") in ("#000000", "#FFFFFF")
