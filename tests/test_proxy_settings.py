import pytest
from PyQt6.QtWidgets import QCheckBox, QLineEdit

from adguard_tray import proxy_settings
from adguard_tray.proxy_settings import ProxySettings, bind_raw_edit, bind_switch, gate, load_yaml

HTTPS = ("https_filtering", "enabled")


@pytest.fixture
def yaml(app, tmp_path, monkeypatch):
    path = tmp_path / "proxy.yaml"
    path.write_text("https_filtering:\n  enabled: true\nfiltered_ports: 80:5221\n"
                    "dns_filtering:\n  upstream: [a, b]\nkeep_me: 1\n")
    monkeypatch.setattr(proxy_settings, "PROXY_YAML", path)
    return path


@pytest.fixture
def switches(yaml):
    model, a, b = ProxySettings(), QCheckBox(), QCheckBox()
    bind_switch(model, a, HTTPS, True)
    bind_switch(model, b, HTTPS, True)
    return model, a, b


def test_two_widgets_on_one_key_stay_in_sync(switches):
    model, a, b = switches
    assert a.isChecked() and b.isChecked()
    a.setChecked(False)
    assert not b.isChecked() and model.dirty() == 1
    a.setChecked(True)
    assert model.dirty() == 0, "back to the original is not an edit"


def test_apply_writes_only_what_was_edited(switches, yaml):
    model, a, b = switches
    edit = QLineEdit()
    bind_raw_edit(model, edit, ("dns_filtering", "upstream"), "default")
    assert edit.text() == "a b"
    edit.textEdited.emit("a b c")
    b.setChecked(False)
    # adguard-cli writes something else in the meantime.
    yaml.write_text(yaml.read_text().replace("keep_me: 1", "keep_me: 2"))
    assert model.apply() == (True, "")
    assert load_yaml() == {"https_filtering": {"enabled": False}, "filtered_ports": "80:5221",
                           "dns_filtering": {"upstream": ["a", "b", "c"]}, "keep_me": 2}
    assert model.dirty() == 0 and not a.isChecked()


def test_discard_and_gate(switches):
    model, a, b = switches
    dependent = QLineEdit()
    gate(a, dependent)
    a.setChecked(False)
    assert not dependent.isEnabled()
    model.discard()
    assert a.isChecked() and b.isChecked() and dependent.isEnabled() and model.dirty() == 0


def test_missing_file(switches, yaml):
    model, *_ = switches
    yaml.unlink()
    model.load()
    assert model.error == "missing"
