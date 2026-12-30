import os
import sqlite3

import pytest

from adguard_tray import store


def line(n, size=100, day=20):
    return (f'{day:02}.12.2026 10:{n // 60:02}:{n % 60:02}.000000 "curl" HTTP2 GET https://h{n}.example/ - 200 '
            f"text/html NONE 0 - 1.2.3.4:443 {size}b 5ms -- NONE\n")


@pytest.fixture
def log(tmp_path):
    return tmp_path / "access.log"


@pytest.fixture
def ingest(tmp_path, log):
    return lambda: store.ingest(tmp_path / "db" / "activity.db", log)


def rotate(log):
    for n in range(8, 0, -1):
        older = log.with_name(f"access.log.{n}")
        if older.exists():
            older.rename(log.with_name(f"access.log.{n + 1}"))
    log.rename(log.with_name("access.log.1"))


def hosts(tmp_path):
    connection = sqlite3.connect(tmp_path / "db" / "activity.db")
    try:
        assert connection.execute("SELECT SUM(total) FROM hourly").fetchone() == connection.execute(
            "SELECT COUNT(*) FROM requests").fetchone()
        return sorted(int(h[1:].split(".")[0]) for (h,) in connection.execute("SELECT host FROM requests"))
    finally:
        connection.close()


def test_two_rotations_between_reads_lose_and_repeat_nothing(tmp_path, log, ingest, monkeypatch):
    monkeypatch.setattr(store, "_prune", lambda connection: None)   # the dates above grow old
    log.write_text(line(1) + line(2))
    assert ingest().added == 2
    with log.open("a") as f:
        f.write(line(3))
    rotate(log)
    log.write_text(line(4) + line(5))
    rotate(log)
    log.write_text(line(6) + line(7)[:40])      # the last line is still being written
    assert ingest().added == 4
    with log.open("a") as f:
        f.write(line(7)[40:])
    assert ingest().added == 1
    assert ingest().added == 0
    assert hosts(tmp_path) == [1, 2, 3, 4, 5, 6, 7]


def test_first_read_takes_rotated_files_too(tmp_path, log, ingest, monkeypatch):
    monkeypatch.setattr(store, "_prune", lambda connection: None)
    log.write_text(line(1))
    rotate(log)
    log.write_text(line(2))
    assert ingest().added == 2
    assert hosts(tmp_path) == [1, 2]


def test_oversized_number_skips_the_line_not_the_log(tmp_path, log, ingest, monkeypatch):
    monkeypatch.setattr(store, "_prune", lambda connection: None)
    log.write_text(line(1) + line(2, size=2 ** 64 - 1) + line(3))
    result = ingest()
    assert (result.added, result.unparsed, result.error) == (2, 1, "")
    assert hosts(tmp_path) == [1, 3]


@pytest.mark.parametrize("existing", [False, True])
def test_history_is_readable_by_its_owner_only(tmp_path, log, ingest, existing):
    db = tmp_path / "db" / "activity.db"
    if existing:            # from a version that left it to the umask
        db.parent.mkdir()
        sqlite3.connect(db).close()
        db.touch()
        db.chmod(0o644)
    log.write_text(line(1))
    old = os.umask(0o022)
    try:
        assert ingest().error == ""
        reader = store._connect(db)
        try:
            modes = {p.name: oct(p.stat().st_mode & 0o777) for p in db.parent.iterdir()}
        finally:
            reader.close()
    finally:
        os.umask(old)
    assert len(modes) == 3 and set(modes.values()) == {"0o600"}, modes


def test_unusable_location_is_reported(tmp_path, log):
    (tmp_path / "activity.db").mkdir()
    log.write_text(line(1))
    assert store.ingest(tmp_path / "activity.db", log).error


def test_tunnel_openers_and_adguards_own_traffic_are_not_requests(tmp_path, log, ingest, monkeypatch):
    monkeypatch.setattr(store, "_prune", lambda connection: None)
    at = "20.12.2026 10:00:00.000000 "
    log.write_text("".join(at + text + "\n" for text in (
        '"manual_proxy" HTTP1 CONNECT - - 200 any NONE 0 - 1.2.3.4:443 58b 23ms -- ',
        '"manual_proxy" TLS - h1.example - - any NONE 0 - - 6580b 70ms -- ',
        '"internal_proxy_client" HTTP1 CONNECT - - 200 any NONE 0 - 1.2.3.4:443 58b 62ms -- ',
        '"internal_proxy_client" HTTP2 GET https://h9.example/f.txt - 200 xhr NONE 0 - 1.2.3.4:443 9b 6ms -- ',
        '"manual_proxy" HTTP1 CONNECT - - 502 any NONE 0 - - 96935b 16ms -- ',
        '"manual_proxy" HTTP1 CONNECT - - 200 any BLOCKED 0 ID=2 - 58b 2ms -- ||h3.example^',
        '"firefox" HTTP3 GET https://h4.example/ - 200 subdocument NONE 0 - 1.2.3.4:443 4232b 195ms -- ',
        '"firefox" IQUIC - h4.example - - any NONE 0 - 1.2.3.4:443 1451763b 274ms -- ',
        '"firefox" IQUIC - h5.example - - any BLOCKED 0 - 1.2.3.4:443 0b 0ms -- ',
        '"firefox" IQUIC - h6.example - - any BLOCKED 1 ID=2 1.2.3.4:443 0b 0ms -- ||h6.example^',
    )))
    result = ingest()
    # the site, the failed tunnel, the blocked one, the HTTP/3 request, the QUIC connection a rule blocked
    assert (result.added, result.unparsed) == (5, 0)
