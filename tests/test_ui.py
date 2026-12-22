import os
import subprocess
import sys
from pathlib import Path

import pytest
from PyQt6.QtGui import QIcon, QPixmap

from adguard_tray import ui

ROOT = Path(__file__).parent.parent


@pytest.fixture
def icon_themes(app, tmp_path):
    """Themes in a search path of their own; Qt starts out with a hicolor that has no icons."""
    saved = QIcon.themeSearchPaths(), QIcon.themeName(), QIcon.fallbackThemeName()

    def add(theme, *icons):
        folder = tmp_path / theme / "16x16"
        folder.mkdir(parents=True)
        (tmp_path / theme / "index.theme").write_text(
            f"[Icon Theme]\nName={theme}\nDirectories=16x16\n\n[16x16]\nSize=16\n")
        for icon in icons:
            pixmap = QPixmap(16, 16)
            pixmap.fill()
            assert pixmap.save(str(folder / f"{icon}.png"))

    add("hicolor")
    QIcon.setThemeSearchPaths([str(tmp_path)])
    QIcon.setThemeName("hicolor")
    QIcon.setFallbackThemeName("hicolor")
    yield add
    QIcon.setThemeSearchPaths(saved[0])
    QIcon.setThemeName(saved[1])
    QIcon.setFallbackThemeName(saved[2])


@pytest.mark.parametrize("theme, icon", [("Adwaita", "view-refresh-symbolic"), ("breeze", "view-refresh")])
def test_installed_theme_is_used_when_the_desktop_names_none(icon_themes, theme, icon):
    icon_themes(theme, icon)
    assert ui.theme_icon(ui.REFRESH_ICONS) is None
    ui.use_installed_icon_theme()
    assert ui.theme_icon(ui.REFRESH_ICONS) is not None


def test_theme_of_the_desktop_is_kept(icon_themes):
    icon_themes("Adwaita", "view-refresh-symbolic")
    icon_themes("Desktop", "view-refresh")
    QIcon.setThemeName("Desktop")
    ui.use_installed_icon_theme()
    assert QIcon.themeName() == "Desktop"


def test_no_theme_installed_changes_nothing(icon_themes):
    ui.use_installed_icon_theme()
    assert QIcon.themeName() == "hicolor"


def test_icon_fills_its_place_on_a_hidpi_screen():
    """The scale is fixed when the app starts, so this needs a process of its own."""
    code = """
from PyQt6.QtCore import QSize
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication
from adguard_tray import ui
app = QApplication([])
plain = QPixmap(64, 64)
plain.fill()
ui.QIcon.hasThemeIcon = lambda name: True
ui.QIcon.fromTheme = lambda name: QIcon(plain)
image = ui.theme_icon(["any"], QColor("red")).pixmap(QSize(16, 16), 2.0).toImage()
assert image.width() == 32, image.width()
assert image.pixelColor(31, 31) == QColor("red"), "icon does not reach the corner"
"""
    env = {**os.environ, "QT_SCALE_FACTOR": "2", "QT_QPA_PLATFORM": "offscreen"}
    result = subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
