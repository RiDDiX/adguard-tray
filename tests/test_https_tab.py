from types import SimpleNamespace

import pytest
from PyQt6 import sip

from adguard_tray import https_tab, proxy_settings
from adguard_tray.proxy_settings import ProxySettings


@pytest.mark.parametrize("ok, msg, tone", [
    (True, "Certificate generated", "success"),
    (False, "Failed to install the certificate", "warning"),
    (False, "Command timed out after 60s", "danger"),
])
def test_certificate_result_picks_the_banner(app, tmp_path, monkeypatch, ok, msg, tone):
    monkeypatch.setattr(proxy_settings, "PROXY_YAML", tmp_path / "proxy.yaml")
    tab = https_tab.HttpsTab(SimpleNamespace(cli=None, settings=ProxySettings()))
    shown = []
    monkeypatch.setattr(tab.banner, "show_message", lambda text, tone="info", **kw: shown.append((text, tone)))
    tab._on_cert_created(ok, msg)
    assert [t for _, t in shown] == [tone]
    assert ("could not be installed" in shown[0][0]) == (tone == "warning")
    sip.delete(tab)
