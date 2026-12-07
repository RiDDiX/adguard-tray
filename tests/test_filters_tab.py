import threading
import time
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from adguard_tray import filters_tab, ui
from adguard_tray.cli import FilterEntry, FilterListResult


class FakeCli:
    def __init__(self):
        noop = lambda *a, **k: (True, "")  # noqa: E731
        self.remove_filter = self.set_filter_title = noop
        self.calls = []
        self.result = (True, "")
        self.groups = {}
        self.gate = None
        self.list_error = ""

    def _record(self, *call):
        self.calls.append(call)
        return self.result

    def enable_filter(self, fid):
        return self._record("enable", fid)

    def disable_filter(self, fid):
        return self._record("disable", fid)

    def add_filter(self, fid):
        return self._record("add", fid)

    def get_filters(self, all_available=False):
        if self.gate:
            self.gate.wait(5)
        return FilterListResult(self.groups, error=self.list_error)

    def update_filters(self):
        return False, "update boom"


@pytest.fixture
def lst(app):
    page = ui.Page()
    lst = filters_tab.FilterList(page, SimpleNamespace(cli=FakeCli(), restart_adguard=lambda: ""))
    yield lst
    wait_idle(lst)
    page.deleteLater()


def wait_idle(lst, timeout=5.0):
    deadline = time.monotonic() + timeout
    while lst._busy or lst._workers:
        assert time.monotonic() < deadline, "list still busy"
        QTest.qWait(10)


def fail(*args):
    return False, "act boom"


def check_filter(lst, added):
    lst.ctx.cli.groups = {"Ads": [FilterEntry(7, "Seven", False, "", is_added=added)]}
    lst.load()
    wait_idle(lst)
    item = lst.tree.topLevelItem(0).child(0)
    item.setCheckState(0, Qt.CheckState.Checked)
    wait_idle(lst)
    return item


@pytest.mark.parametrize("added, call", [
    (False, ("add", "7")),
    (True, ("enable", 7)),
])
def test_checking_a_filter_adds_or_enables_it(lst, added, call):
    check_filter(lst, added)
    assert lst.ctx.cli.calls == [call]


def test_failed_add_unchecks_the_filter(lst):
    lst.ctx.cli.result = (False, "act boom")
    item = check_filter(lst, added=False)
    assert lst.ctx.cli.calls == [("add", "7")]
    assert item.checkState(0) == Qt.CheckState.Unchecked
    assert lst.banner.text.text() == lst.txt["enable_error"].format("Seven")
    assert "act boom" in lst.banner.details.toPlainText()


def test_failing_reload_keeps_update_error(lst):
    lst.ctx.cli.list_error = "list boom"
    lst._run_update()
    wait_idle(lst)
    assert lst.banner.text.text() == filters_tab._t("Update failed.")
    details = lst.banner.details.toPlainText()
    assert "update boom" in details and "list boom" in details


def test_action_failing_during_load_keeps_its_error(lst):
    cli = lst.ctx.cli
    cli.gate = threading.Event()
    lst.load()
    lst._act(fail, done="", error="Act failed")
    deadline = time.monotonic() + 5
    while lst._acting:
        assert time.monotonic() < deadline
        QTest.qWait(10)
    cli.list_error = "list boom"
    cli.gate.set()
    wait_idle(lst)
    assert lst.banner.text.text() == "Act failed"
    details = lst.banner.details.toPlainText()
    assert "act boom" in details and "list boom" in details
    assert lst._failed is None


def test_action_error_is_not_kept_without_a_load(lst):
    lst._act(fail, done="", error="Act failed")
    wait_idle(lst)
    assert lst.banner.text.text() == "Act failed"
    lst.ctx.cli.list_error = "list boom"
    lst.load()
    wait_idle(lst)
    assert lst.banner.text.text() == lst.txt["load_error"]
