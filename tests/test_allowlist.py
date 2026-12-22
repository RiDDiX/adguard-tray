import pytest

from adguard_tray import _allowlist


@pytest.fixture
def rules(tmp_path, monkeypatch):
    path = tmp_path / "user.txt"
    monkeypatch.setattr(_allowlist, "USER_RULES_FILE", path)
    return path


def test_allow_covers_requests_and_replaces_the_block(rules):
    rules.write_text("\ufeff! mine\n||Ads.example^\n||other.example^\n", encoding="utf-8")
    assert _allowlist.set_domain_rule("ads.example", True) == (True, "@@||ads.example^$important")
    assert rules.read_text() == "! mine\n||other.example^\n@@||ads.example^$important\n"


def test_block_removes_every_exception_for_the_host(rules):
    rules.write_text("@@||a.example^$important\n@@||a.example^$important,document\n"
                     "@@||b.example^$important,document\n||keep.example^$third-party\n")
    assert _allowlist.set_domain_rule("a.example", False) == (True, "||a.example^")
    assert rules.read_text() == ("@@||b.example^$important,document\n||keep.example^$third-party\n"
                                 "||a.example^\n")


def test_same_rule_twice_is_written_once(rules):
    for _ in range(2):
        assert _allowlist.set_domain_rule("a.example", False)[0]
    assert rules.read_text() == "||a.example^\n"


def test_unreadable_rules_are_not_overwritten(rules):
    rules.write_bytes(b"||caf\xe9.example^\n")
    ok, error = _allowlist.set_domain_rule("a.example", True)
    assert not ok and error
    assert _allowlist.save_user_rules(["a.example"], [])[0] is False
    assert rules.read_bytes() == b"||caf\xe9.example^\n"


def test_save_merges_with_what_changed_on_disk(rules):
    rules.write_text("@@||old.example^$important,document\n@@||gone.example^$important,document\n")
    loaded, other = _allowlist.load_user_rules()
    # Another program adds an exception and a rule while the page is open.
    rules.write_text(rules.read_text() + "@@||late.example^$important,document\n||ads.example^\n")
    assert _allowlist.save_user_rules(["old.example", "new.example"], other, loaded) == (True, "")
    domains, lines = _allowlist.load_user_rules()
    assert domains == ["late.example", "new.example", "old.example"]
    assert lines == ["||ads.example^"]


def test_write_keeps_symlink_and_mode(rules, tmp_path):
    target = tmp_path / "dotfiles.txt"
    target.write_text("||x.example^\n")
    target.chmod(0o640)
    rules.symlink_to(target)
    assert _allowlist.set_domain_rule("a.example", False)[0]
    assert rules.is_symlink() and target.read_text() == "||x.example^\n||a.example^\n"
    assert target.stat().st_mode & 0o777 == 0o640
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dotfiles.txt", "user.txt"]
