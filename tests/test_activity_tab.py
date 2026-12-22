from types import SimpleNamespace

import pytest
from PyQt6.QtTest import QTest

from adguard_tray import _allowlist, activity_tab, store


@pytest.fixture
def tab(app, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "activity.db")
    monkeypatch.setattr(_allowlist, "USER_RULES_FILE", tmp_path / "user.txt")
    monkeypatch.setenv("AG_CLI_DATA_PATH", str(tmp_path))
    restarts = []
    tab = activity_tab.ActivityTab(SimpleNamespace(restart_adguard=lambda: restarts.append(1) or "restarts"))
    tab.restarts = restarts
    yield tab
    for worker in list(tab._workers):
        worker.wait(5000)
    QTest.qWait(20)
    tab.deleteLater()


def test_allow_then_block_leaves_only_the_block(tab):
    tab._set_domain("ads.example")
    tab.btn_allow.click()
    assert _allowlist.USER_RULES_FILE.read_text() == "@@||ads.example^$important\n"
    tab.btn_block.click()
    assert _allowlist.USER_RULES_FILE.read_text() == "||ads.example^\n"
    assert "||ads.example^" in tab.banner.text.text()
    assert len(tab.restarts) == 2


def test_failed_rule_does_not_restart(tab):
    _allowlist.USER_RULES_FILE.write_bytes(b"\xe9\n")
    tab._set_domain("ads.example")
    tab.btn_allow.click()
    assert tab.restarts == []
    assert tab.banner.text.text() == activity_tab._t("Could not add the rule.")
