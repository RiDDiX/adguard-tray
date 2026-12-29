from adguard_tray import quic

OTHERS = [
    '// user_pref("network.http.http3.enable", true);',
    'user_pref("network.http.http3.enable_qlog", true);',
    'user_pref("browser.startup.page", 3); // network.http.http3.enable',
]


def test_firefox_switch_keeps_every_other_line(tmp_path):
    user_js = tmp_path / "user.js"
    user_js.write_text("\n".join([OTHERS[0], 'user_pref("network.http.http3.enable", true);', *OTHERS[1:]]) + "\n")
    for enabled, value in ((False, "false"), (True, "true"), (False, "false")):
        assert quic.set_firefox_http3(tmp_path, enabled) == (True, "")
        assert user_js.read_text().splitlines() == [*OTHERS, f'user_pref("network.http.http3.enable", {value});']
        assert quic.firefox_http3_disabled(tmp_path) is not enabled


def test_firefox_switch_leaves_an_unreadable_file_alone(tmp_path):
    user_js = tmp_path / "user.js"
    user_js.write_bytes(b"\xff\xfe broken")
    assert not quic.set_firefox_http3(tmp_path, False)[0]
    assert user_js.read_bytes() == b"\xff\xfe broken"
