import time
import zipfile
from types import SimpleNamespace

import pytest
from PyQt6.QtTest import QTest

from adguard_tray import cli, diagnostics_tab


@pytest.mark.parametrize("export, import_, expected", [
    ("Exported", "Imported", "Settings exported"),
    ("Failed to export settings: disk full", "Imported", "Could not export the settings."),
    ("Exported", "Failed to import settings: bad archive", "Could not import the settings."),
])
def test_import_says_whether_the_backup_and_the_import_worked(app, tmp_path, monkeypatch, export, import_, expected):
    # adguard-cli exits 0 either way.
    monkeypatch.setattr(cli, "_run", lambda args, **kw: (0, export if args[1] == "export-settings" else import_, ""))
    monkeypatch.setattr(diagnostics_tab, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(diagnostics_tab.ui, "confirm", lambda *args: True)
    archive = tmp_path / "settings.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("filters.yaml", "")
    monkeypatch.setattr(diagnostics_tab.QFileDialog, "getOpenFileName", lambda *args, **kw: (str(archive), ""))
    restarts = []
    ctx = SimpleNamespace(cli=cli.AdGuardCLI(), settings=SimpleNamespace(load=lambda: None),
                          restart_adguard=lambda: restarts.append(1) or "")
    tab = diagnostics_tab.DiagnosticsTab(ctx)
    tab._import_settings()
    end = time.monotonic() + 5
    while tab._workers:
        assert time.monotonic() < end
        QTest.qWait(10)
    assert expected in tab.banner.text.text()
    assert bool(restarts) is import_.startswith("Imported")
    tab.deleteLater()
