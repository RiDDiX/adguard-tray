import io
import os
import tarfile
from types import SimpleNamespace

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


def _link(name, target):
    info = tarfile.TarInfo(name)
    info.type, info.linkname = tarfile.SYMTYPE, target
    return info


def _file(name, size=0):
    info = tarfile.TarInfo(name)
    info.size = size
    return info


@pytest.mark.parametrize("members, accepted", [
    ([_file("app/a.py", 1)], True),
    ([_link("app/link", "/tmp")], False),
    ([_file("../escape.py")], False),
    ([_file("/etc/escape.py")], False),
    ([_file("app/a", updates.MAX_EXTRACTED_BYTES), _file("app/b", 1)], False),
])
def test_only_plain_files_inside_the_folder_are_unpacked(tmp_path, members, accepted):
    archive = SimpleNamespace(getmembers=lambda: members)
    assert (updates._check_members(archive, tmp_path) == "") is accepted


def test_a_refused_archive_writes_nothing(tmp_path):
    archive = tmp_path / "bad.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.addfile(_file("app/good.py"))
        tar.addfile(_file("../escape.py"))
    assert updates._extract(archive, tmp_path / "src")
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["bad.tar.gz", "src"]


def test_pacman_is_only_looked_for_in_usr_bin(monkeypatch):
    # Debian's /usr/games/pacman is an arcade game.
    asked = []
    monkeypatch.setattr(updates.shutil, "which", lambda name, path=None: asked.append((name, path)))
    updates.detect_install()
    assert asked == [("pacman", "/usr/bin")]
