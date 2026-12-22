import io
import os
import tarfile

import pytest

from adguard_tray import updates


@pytest.fixture
def install(tmp_path, monkeypatch):
    root = tmp_path / "app"
    package = root / "adguard_tray"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('__version__ = "1.0.0"\n')
    (package / "gone.py").write_text("")

    def download(url, target, **kwargs):
        with tarfile.open(target, "w:gz") as tar:
            for name, text in (("adguard_tray/__init__.py", '__version__ = "2.0.0"\n'), ("adguard-tray.py", "new\n")):
                info = tarfile.TarInfo(f"adguard-tray-2.0.0/{name}")
                info.size = len(text)
                tar.addfile(info, io.BytesIO(text.encode()))
        return ""

    monkeypatch.setattr(updates, "_download", download)
    found = updates.Install("local", root)
    assert found.can_self_update
    return found


def release(version="2.0.0"):
    return updates.Release(version, "https://example.com")


def files(install):
    return sorted(str(p.relative_to(install.root)) for p in install.root.rglob("*") if p.is_file())


def version(install):
    return updates._version_of(install.root / "adguard_tray")


def test_update_replaces_the_package(install):
    ok, msg = updates.self_update(release(), install)
    assert ok, msg
    assert version(install) == "2.0.0"
    assert files(install) == ["adguard-tray.py", "adguard_tray/__init__.py"]


def test_wrong_version_in_the_download_changes_nothing(install):
    assert not updates.self_update(release("3.0.0"), install)[0]
    assert version(install) == "1.0.0"


def test_failed_swap_puts_the_old_version_back(install, monkeypatch):
    replace = os.replace

    def failing(src, dst):
        if ".new-" in str(src):
            raise OSError("disk trouble")
        replace(src, dst)

    monkeypatch.setattr(updates.os, "replace", failing)
    ok, msg = updates.self_update(release(), install)
    assert not ok and "disk trouble" in msg
    assert version(install) == "1.0.0"
    assert files(install) == ["adguard_tray/__init__.py", "adguard_tray/gone.py"]


def test_backup_stays_when_it_cannot_be_put_back(install, monkeypatch):
    replace = os.replace

    def failing(src, dst):
        if ".new-" in str(src) or ".old-" in str(src):
            raise OSError("disk trouble")
        replace(src, dst)

    monkeypatch.setattr(updates.os, "replace", failing)
    ok, msg = updates.self_update(release(), install)
    backups = list(install.root.glob(".adguard_tray.old-*"))
    assert not ok and len(backups) == 1 and str(backups[0]) in msg
    assert updates._version_of(backups[0]) == "1.0.0"


def test_check_update_hint_for_a_local_install(install, monkeypatch, capsys):
    from adguard_tray import main

    monkeypatch.setattr(updates, "check", lambda: (release("99.0.0"), True, ""))
    monkeypatch.setattr(updates, "detect_install", lambda: install)
    assert main._run_update(install=False) == 0
    assert "adguard-tray --update" in capsys.readouterr().out
