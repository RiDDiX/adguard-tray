"""XDG autostart entry for adguard-tray (~/.config/autostart/adguard-tray.desktop)."""

import logging
import os
import re
import shlex
from pathlib import Path

from ._allowlist import write_atomic

logger = logging.getLogger(__name__)

AUTOSTART_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"
AUTOSTART_FILE = AUTOSTART_DIR / "adguard-tray.desktop"


def autostart_enabled() -> bool:
    """True when the XDG autostart entry exists and isn't disabled in place.

    KDE's and GNOME's autostart tools keep the file and set Hidden=true /
    X-GNOME-Autostart-enabled=false instead of deleting it.
    """
    try:
        text = AUTOSTART_FILE.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return False
    entry = {}
    group = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            group = line
        elif group == "[Desktop Entry]" and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            entry[key.strip().lower()] = value.strip().lower()
    return (bool(entry.get("exec")) and entry.get("hidden") != "true"
            and entry.get("x-gnome-autostart-enabled") != "false")


def set_autostart(enable: bool, exec_path) -> tuple[bool, str]:
    """Create or remove the entry. Returns (ok, error) so the UI can say why."""
    try:
        if enable:
            AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
            # Atomic: a half-written entry would still count as "enabled".
            write_atomic(AUTOSTART_FILE, desktop_entry(exec_path))
            logger.info("Autostart entry created: %s", AUTOSTART_FILE)
        else:
            AUTOSTART_FILE.unlink(missing_ok=True)
            logger.info("Autostart entry removed")
        return True, ""
    except OSError as exc:
        logger.error("Could not %s the autostart entry: %s", "create" if enable else "remove", exc)
        return False, str(exc)


def _xdg_quote(arg: str) -> str:
    """Quote one Exec argument per the XDG Desktop Entry spec."""
    if not arg or any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
        arg = f'"{escaped}"'
    return arg.replace("%", "%%")       # field codes are expanded inside quotes too


def _xdg_escape(value: str) -> str:
    """String-value escaping, applied on top of the Exec quoting."""
    return value.replace("\\", "\\\\").replace("\n", "\\n")


def desktop_entry(exec_path) -> str:
    """Autostart entry for *exec_path* (a string or an argv list).

    Exec arguments are quoted per the XDG spec, and TryExec points at the
    script rather than the interpreter, so the desktop skips a stale entry
    instead of failing silently at every login.
    """
    if isinstance(exec_path, str):
        try:
            parts = shlex.split(exec_path) or [exec_path]
        except ValueError:  # unbalanced quotes – treat it as one path
            parts = [exec_path]
    else:
        parts = list(exec_path) or [""]
    # "python3 /path/app.py" → check the script, not the interpreter
    tryexec = parts[1] if len(parts) > 1 and re.fullmatch(r"python[\d.]*", Path(parts[0]).name) else parts[0]
    return _DESKTOP_TEMPLATE.format(
        exec=_xdg_escape(" ".join(_xdg_quote(p) for p in parts)), tryexec=_xdg_escape(tryexec)
    )


_DESKTOP_TEMPLATE = """\
[Desktop Entry]
Type=Application
Name=AdGuard Tray
GenericName=AdGuard CLI Monitor
Comment=System tray monitor and controller for adguard-cli
Comment[de]=System tray Überwachung und Steuerung für adguard-cli
Comment[zh_CN]=adguard-cli 的系统托盘监视器和控制器
Comment[es]=Monitor y control de adguard-cli en la bandeja del sistema
Comment[fr]=Moniteur et contrôleur d’adguard-cli dans la zone de notification
Comment[it]=Monitor e controllo di adguard-cli nel vassoio di sistema
Comment[ja]=adguard-cliを監視・操作するシステムトレイアプリ
Comment[ko]=adguard-cli용 시스템 트레이 모니터 및 컨트롤러
Comment[nl]=Monitor en bediening voor adguard-cli in het systeemvak
Comment[pl]=Monitorowanie i sterowanie adguard-cli z tacki systemowej
Comment[pt_BR]=Monitor e controle do adguard-cli na bandeja do sistema
Comment[ru]=Мониторинг и управление adguard-cli из системного лотка
Comment[tr]=adguard-cli için sistem tepsisi izleme ve denetim aracı
Comment[uk]=Монітор і керування adguard-cli у системному лотку
Comment[zh_TW]=adguard-cli 的系統匣監控與控制工具
Exec={exec}
TryExec={tryexec}
Icon=security-high
Categories=Network;Security;System;
Keywords=adguard;dns;privacy;security;ad-blocker;filter;
StartupNotify=false
X-GNOME-Autostart-enabled=true
"""
