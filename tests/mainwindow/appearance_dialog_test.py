from mainwindow.appearance_dialog import (
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    clamp_font_size,
)


def test_clamp_font_size_should_limit_size_to_10_to_32_points():
    assert (MIN_FONT_SIZE, MAX_FONT_SIZE) == (10, 32)
    assert clamp_font_size(4) == 10
    assert clamp_font_size(99) == 32
    assert clamp_font_size(18) == 18
