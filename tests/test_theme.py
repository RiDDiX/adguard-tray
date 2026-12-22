import pytest
from PyQt6.QtGui import QColor

from adguard_tray.theme import Tokens, builtin_palette, contrast, is_dark, watcher


def test_contrast_formula():
    assert round(contrast(QColor("#000"), QColor("#fff")), 1) == 21.0
    assert round(contrast(QColor("#777"), QColor("#fff")), 2) == 4.48


@pytest.mark.parametrize("dark", [False, True])
def test_palette_is_readable(app, dark):
    t = Tokens(builtin_palette(dark))
    assert t.dark is dark
    for tone in ("success", "warning", "danger"):
        for surface in (t.card, t.window, t.tint[tone], t.badge[tone]):
            assert contrast(t.tone_text[tone], surface) >= 4.5, tone
    assert contrast(t.secondary, t.card) >= 4.5 and contrast(t.secondary, t.sidebar) >= 4.5
    assert contrast(t.accent, t.card) >= 3.0 and contrast(t.switch_off, t.card) >= 3.0


def test_appearance_switches_the_palette(app):
    try:
        watcher().set_mode("dark")
        assert is_dark(app.palette())
        watcher().set_mode("light")
        assert not is_dark(app.palette())
    finally:
        watcher().set_mode("")
