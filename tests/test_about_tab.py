import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from adguard_tray import about_tab

ROOT = Path(__file__).parent.parent


def test_self_update_loads_every_module_before_it_starts(monkeypatch):
    order = []
    monkeypatch.setattr(about_tab, "_load_all_modules", lambda: order.append("load"))
    page = SimpleNamespace(_release="r", _set_app_result=lambda text: None, _set_app_busy=lambda busy: None,
                           _start=lambda worker, done: order.append("start"), _on_app_installed=None)
    about_tab.AboutTab._do_app_install(page)
    assert order == ["load", "start"]


def test_load_all_modules():
    # In a process of its own: here, other tests have imported most of them.
    code = ("import sys; from adguard_tray import about_tab; about_tab._load_all_modules();"
            "print(*(m.removeprefix('adguard_tray.') for m in sys.modules if m.startswith('adguard_tray.')))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    modules = {p.stem for p in (ROOT / "adguard_tray").glob("*.py")} - {"__init__"}
    assert len(modules) > 30 and modules <= set(out.split())
