import pytest

from auslieferung.schemes import (
    DARK,
    DEFAULT_SCHEME,
    LIGHT,
    LIGHT_TEXT_SURFACE,
    MAX_SCHEMES,
    MIN_TEXT_CONTRAST,
    SCHEMES,
    contrast_ratio,
    custom_scheme,
    darkened_for,
    key_colors,
    mix,
    normalize_color,
    resolve_schemes,
    scheme_keys,
    scheme_or_default,
    schemes_for,
    text_color_for,
)

ORIGINAL_ORANGE_DARK = {
    "base": "#FF9F0A",
    "top": "#FFC870",
    "bottom": "#E08600",
    "hover": "#FFB340",
    "hover_top": "#FFD48F",
    "hover_bottom": "#E89512",
}
ORIGINAL_ORANGE_LIGHT = {
    "base": "#FF9500",
    "top": "#FFC266",
    "bottom": "#E08300",
    "border": "#CC7700",
    "readable": "#9A5200",
}
CHANNEL_TOLERANCE = 10
DARK_KEY_SURFACE = "#333333"


def channel_distance(first, second):
    return max(abs(int(first[i : i + 2], 16) - int(second[i : i + 2], 16)) for i in (1, 3, 5))


def test_schemes_should_offer_more_than_customer_may_choose():
    assert len(SCHEMES) > MAX_SCHEMES
    assert len(set(scheme_keys())) == len(SCHEMES)
    assert len({scheme.title for scheme in SCHEMES}) == len(SCHEMES)
    assert scheme_keys()[0] == DEFAULT_SCHEME


@pytest.mark.parametrize("scheme", SCHEMES, ids=lambda scheme: scheme.key)
def test_schemes_should_use_valid_hex_colors_only(scheme):
    for color in (
        scheme.dark_background,
        scheme.dark_accent,
        scheme.light_background,
        scheme.light_accent,
    ):
        assert normalize_color(color) == color


@pytest.mark.parametrize("scheme", SCHEMES, ids=lambda scheme: scheme.key)
def test_schemes_should_keep_dark_accent_readable_on_window_and_keys(scheme):
    assert contrast_ratio(scheme.dark_accent, scheme.dark_background) >= MIN_TEXT_CONTRAST
    assert contrast_ratio(scheme.dark_accent, DARK_KEY_SURFACE) >= 3


@pytest.mark.parametrize("scheme", SCHEMES, ids=lambda scheme: scheme.key)
@pytest.mark.parametrize("theme", [DARK, LIGHT])
def test_key_colors_should_keep_key_label_readable(scheme, theme):
    colors = key_colors(scheme.accent(theme))

    assert contrast_ratio(colors.label, colors.base) >= 3
    assert contrast_ratio(colors.on, colors.base) >= 3


@pytest.mark.parametrize("scheme", SCHEMES, ids=lambda scheme: scheme.key)
def test_key_colors_should_keep_light_text_accent_readable(scheme):
    readable = key_colors(scheme.light_accent).readable

    assert contrast_ratio(readable, LIGHT_TEXT_SURFACE) >= MIN_TEXT_CONTRAST
    assert contrast_ratio(readable, scheme.light_background) >= MIN_TEXT_CONTRAST


def test_key_colors_should_derive_orange_close_to_original_design():
    dark = key_colors("#FF9F0A")
    light = key_colors("#FF9500")

    for name, original in ORIGINAL_ORANGE_DARK.items():
        assert channel_distance(getattr(dark, name), original) <= CHANNEL_TOLERANCE, name
    for name, original in ORIGINAL_ORANGE_LIGHT.items():
        assert channel_distance(getattr(light, name), original) <= CHANNEL_TOLERANCE, name


def test_schemes_should_give_background_and_accent_per_theme():
    orange = SCHEMES[0]

    assert (orange.background(DARK), orange.accent(DARK)) == ("#000000", "#FF9F0A")
    assert (orange.background(LIGHT), orange.accent(LIGHT)) == ("#F2F2F2", "#FF9500")


def test_mix_should_take_share_of_first_color():
    assert mix("#FFFFFF", "#000000", 1) == "#FFFFFF"
    assert mix("#FFFFFF", "#000000", 0) == "#000000"
    assert mix("#FF0000", "#0000FF", 0.5) == "#800080"


def test_darkened_for_should_keep_readable_colors_and_darken_others():
    assert darkened_for("#000000", "#FFFFFF") == "#000000"
    darker = darkened_for("#FFCC00", "#FFFFFF")

    assert darker != "#FFCC00"
    assert contrast_ratio(darker, "#FFFFFF") >= MIN_TEXT_CONTRAST


def test_schemes_for_should_return_all_schemes_for_none():
    assert schemes_for(None) == SCHEMES


def test_schemes_for_should_keep_given_order():
    assert [scheme.key for scheme in schemes_for(["rot", "orange"])] == ["rot", "orange"]


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        (["orange", "gibts_nicht"], "Unbekannte Farbschemata: gibts_nicht"),
        (["orange", "orange"], "doppelt"),
        ([], "1 bis 4"),
        (["orange", "blau", "gruen", "rot", "violett"], "1 bis 4"),
    ],
)
def test_schemes_for_throws_value_error_when_selection_invalid(keys, message):
    with pytest.raises(ValueError, match=message):
        schemes_for(keys)


def test_scheme_or_default_should_keep_allowed_scheme():
    allowed = schemes_for(["blau", "rot"])

    assert scheme_or_default("rot", allowed).key == "rot"


def test_scheme_or_default_should_take_first_choice_of_customer():
    allowed = schemes_for(["blau", "orange"])

    assert scheme_or_default("gruen", allowed).key == "blau"
    assert scheme_or_default("", allowed).key == "blau"


def test_scheme_or_default_should_prefer_default_scheme_without_delivery():
    assert scheme_or_default("", schemes_for(None)).key == DEFAULT_SCHEME


def test_scheme_or_default_should_fall_back_to_first_allowed_scheme():
    allowed = schemes_for(["blau", "rot"])

    assert scheme_or_default("orange", allowed).key == "blau"
    assert scheme_or_default("", allowed).key == "blau"


def firm(key="eigen_1", title="Firmenfarben", dark_accent="#00C2A8"):
    return custom_scheme(key, title, "#101820", dark_accent, "#FAFAFA", "#007A6C")


def test_custom_scheme_should_accept_any_rgb_colors():
    scheme = firm()

    assert (scheme.key, scheme.title) == ("eigen_1", "Firmenfarben")
    assert (scheme.background(DARK), scheme.accent(LIGHT)) == ("#101820", "#007A6C")
    assert contrast_ratio(key_colors(scheme.light_accent).readable, LIGHT_TEXT_SURFACE) >= 4.5


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"key": "orange"}, "Schlüssel"),
        ({"key": "eigen_ä-1"}, "Schlüssel"),
        ({"title": "  "}, "Name"),
        ({"title": "x" * 31}, "Name"),
        ({"dark_accent": "#151F28"}, "Kontrast"),
        ({"dark_accent": "grün"}, "#RRGGBB"),
    ],
)
def test_custom_scheme_throws_value_error_when_values_invalid(changes, message):
    with pytest.raises(ValueError, match=message):
        firm(**changes)


def test_resolve_schemes_should_mix_templates_and_custom_schemes():
    own = firm()

    assert [scheme.key for scheme in resolve_schemes(["blau", own])] == ["blau", "eigen_1"]
    assert resolve_schemes(None) == SCHEMES
    with pytest.raises(ValueError, match="doppelt"):
        resolve_schemes([own, firm(title="Anders")])
    with pytest.raises(ValueError, match="1 bis 4"):
        resolve_schemes(["orange", "blau", "rot", "gruen", own])


@pytest.mark.parametrize(
    ("background", "expected"),
    [
        ("#000000", "#FFFFFF"),
        ("#FFFFFF", "#000000"),
        ("#1C1C1C", "#FFFFFF"),
        ("#ff9f0a", "#000000"),
        ("#0000FF", "#FFFFFF"),
        ("#FFFF00", "#000000"),
        ("#808080", "#000000"),
    ],
)
def test_text_color_for_should_pick_color_with_higher_contrast(background, expected):
    assert text_color_for(background) == expected


def test_text_color_for_throws_value_error_when_color_invalid():
    with pytest.raises(ValueError):
        text_color_for("rot")
    with pytest.raises(ValueError):
        text_color_for("#12345")


def test_contrast_ratio_should_be_21_for_black_on_white():
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21)
    assert contrast_ratio("#FFFFFF", "#FFFFFF") == pytest.approx(1)


