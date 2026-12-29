import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from adguard_tray import main

ROOT = Path(__file__).parent.parent


def test_missing_cli_dialog_survives_its_own_button(app, monkeypatch):
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    main._dependency_doctor(SimpleNamespace(BINARY="adguard-cli"))
    box = main._doctor_box
    assert box.windowModality() == Qt.WindowModality.NonModal, "the manager window must stay usable"
    button = box.escapeButton()
    del box     # as in the app: the module global is the only reference
    button.click()
    QTest.qWait(50)
    assert main._doctor_box is None


def test_missing_cli_dialog_copies_the_command_the_terminal_would_run(app, monkeypatch):
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    monkeypatch.setattr(main.installer, "install_command", lambda product: f"install {product}")
    main._dependency_doctor(SimpleNamespace(BINARY="adguard-cli"))
    copy = next(b for b in main._doctor_box.buttons() if b.text() == main._t("Copy install command"))
    copy.click()
    QTest.qWait(50)
    assert app.clipboard().text() == "install adguard-cli"


def run_python(code, home):
    # In a process of its own: here, other tests have imported most modules.
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "HOME": str(home)},
                          capture_output=True, text=True, timeout=60)


def test_load_all_modules(tmp_path):
    result = run_python(
        "import sys; from adguard_tray import main; main._load_all_modules();"
        "print(*(m.removeprefix('adguard_tray.') for m in sys.modules if m.startswith('adguard_tray.')))", tmp_path)
    modules = {p.stem for p in (ROOT / "adguard_tray").glob("*.py")} - {"__init__"}
    assert len(modules) > 30 and modules <= set(result.stdout.split()), result.stderr


def test_start_loads_every_module_before_the_tray_shows(tmp_path):
    result = run_python(
        "import sys; from adguard_tray import main; main._load_all_modules = lambda: sys.exit(7);"
        "main.AdGuardTray = lambda *args: sys.exit(1); main.main()", tmp_path)
    assert result.returncode == 7, result.stderr
