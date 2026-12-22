import sys

import pytest

from adguard_tray import certs

NAME = "AdGuard Personal CA"
OLD = "-----BEGIN CERTIFICATE-----\nT0xE\n-----END CERTIFICATE-----\n"
NEW = "-----BEGIN CERTIFICATE-----\nTkVX\n-----END CERTIFICATE-----\n"

# A stand-in certutil: the "database" is one file per certificate in the folder.
CERTUTIL = """#!{python}
import pathlib, sys
args = sys.argv[1:]
db = pathlib.Path(args[1].removeprefix("sql:"))
name = args[args.index("-n") + 1] if "-n" in args else ""
entry = db / f"{{name}}.entry"
if "-A" in args:
    pem = pathlib.Path(args[args.index("-i") + 1]).read_text()
    if (db / "refuse").exists() and "TkVX" in pem:
        sys.exit("SEC_ERROR_ADDING_CERT")
    entry.write_text(pem)
elif "-D" in args:
    if not entry.exists():
        sys.exit(1)
    entry.unlink()
elif name:
    if not entry.exists():
        sys.exit(1)
    print(entry.read_text(), end="")
else:
    for found in db.glob("*.entry"):
        print(found.stem.ljust(60), "C,,")
"""


@pytest.fixture
def store(tmp_path, monkeypatch):
    tool = tmp_path / "certutil"
    tool.write_text(CERTUTIL.format(python=sys.executable))
    tool.chmod(0o755)
    monkeypatch.setattr(certs, "certutil_path", lambda: str(tool))
    monkeypatch.setattr(certs, "HOME", tmp_path)
    monkeypatch.delenv("SUDO_USER", raising=False)
    monkeypatch.delenv("PKEXEC_UID", raising=False)
    (tmp_path / "ca.crt").write_text(NEW)
    db = tmp_path / "nssdb"
    db.mkdir()
    (db / f"{NAME}.entry").write_text(OLD)
    return db


def install(store):
    return certs.install_ca(store.parent / "ca.crt", NAME, [certs.CertTarget("Browser", store)])[0]


def test_new_certificate_replaces_the_old_one(store):
    target = install(store)
    assert target.ok, target.error
    assert [p.read_text() for p in store.iterdir()] == [NEW]


def test_failed_import_puts_the_old_certificate_back(store):
    (store / "refuse").touch()
    target = install(store)
    assert not target.ok and "SEC_ERROR_ADDING_CERT" in target.error
    assert (store / f"{NAME}.entry").read_text() == OLD
    assert sorted(p.name for p in store.iterdir()) == [f"{NAME}.entry", "refuse"]
