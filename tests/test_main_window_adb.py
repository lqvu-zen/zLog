"""The adb-error guard (`_run_adb`) routes failures to a reporter, unchanged."""

from __future__ import annotations

import pytest


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    return MainWindow()


@pytest.fixture(autouse=True)
def _no_real_adb_setup_dialog(monkeypatch):
    """None of the tests below exercise the adb-setup prompt itself (see
    test_adb_setup_prompt.py) — stub it so a "missing adb" scenario here can
    never block on a real modal dialog, regardless of whether this test
    machine actually has adb on PATH. The prompt's orchestration lives in
    ui/adb_setup_flow.py (see main-window-drift.md), not main_window.py."""
    from zlog.ui import adb_setup_flow

    monkeypatch.setattr(adb_setup_flow, "ask_adb_setup", lambda parent: "later")


def test_run_adb_returns_result_on_success(window):
    assert window._run_adb(
        lambda: ["ok"], missing_msg="m", error_prefix="e", report=lambda _m: None
    ) == ["ok"]


def test_run_adb_reports_missing_adb(window):
    seen = []
    out = window._run_adb(
        lambda: (_ for _ in ()).throw(FileNotFoundError()),
        missing_msg="adb not found.",
        error_prefix="Could not X",
        report=seen.append,
    )
    assert out is None and seen == ["adb not found."]


def test_run_adb_reports_generic_failure_with_prefix(window):
    seen = []
    out = window._run_adb(
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
        missing_msg="adb not found.",
        error_prefix="Could not list devices",
        report=seen.append,
    )
    assert out is None and seen == ["Could not list devices: boom"]


# --- refresh_devices() stays usable with no adb (docs/plans/usable-without-adb.md) --


def _fail_with_missing_adb(*_a, **_k):
    raise FileNotFoundError()


def test_refresh_devices_windows_offers_this_pc_when_adb_missing(window, monkeypatch):
    """The bug: refresh_devices() used to return early on a missing adb, so
    _populate_devices (the only place "This PC" is added) never ran and the
    picker/Start stayed dead. Driving the public entry point (not
    _populate_devices directly) is what would have caught it."""
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: True)
    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)

    window.refresh_devices()

    assert window.device_box.isEnabled()
    assert window.device_box.findData("local:dbwin") >= 0
    assert window.stream_btn.isEnabled()


def test_refresh_devices_non_windows_still_shows_no_devices_when_adb_missing(window, monkeypatch):
    """Off Windows there's no local source to fall back to, so the disabled
    "No devices" picker is unchanged from before this fix."""
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: False)
    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)

    window.refresh_devices()

    assert window.device_box.isEnabled() is False
    assert window.device_box.itemText(0) == "No devices"
    assert window.stream_btn.isEnabled() is False


def test_refresh_devices_missing_adb_message_shown_once(window, monkeypatch):
    """A Windows-only user shouldn't be nagged about Android tooling on every
    Refresh; the informational message is a one-shot until adb comes back."""
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: True)
    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)
    window._adb_missing_reported = False  # deterministic regardless of the test machine's adb

    window.refresh_devices()
    first = window.statusBar().currentMessage()
    assert "This PC is still available" in first
    assert not window.adb_status.isHidden()

    window.statusBar().clearMessage()
    window.refresh_devices()
    second = window.statusBar().currentMessage()
    assert "This PC is still available" not in second  # not repeated
    assert not window.adb_status.isHidden()

    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: [])
    window.refresh_devices()  # adb is back; re-arms the one-shot notice
    assert window.adb_status.isHidden()

    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)
    window.refresh_devices()
    third = window.statusBar().currentMessage()
    assert "This PC is still available" in third


def test_refresh_devices_generic_adb_failure_reported_every_time(window, monkeypatch):
    """A real, ongoing adb problem (as opposed to adb simply not being
    installed) must keep being reported — the message just stops being framed
    as fatal (This PC still offered on Windows)."""
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: True)
    monkeypatch.setattr(
        mw, "list_devices", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom"))
    )

    window.refresh_devices()
    assert "Could not list devices: boom" in window.statusBar().currentMessage()
    window.statusBar().clearMessage()
    window.refresh_devices()
    assert "Could not list devices: boom" in window.statusBar().currentMessage()
    assert window.device_box.findData("local:dbwin") >= 0  # still usable


def test_get_adb_with_a_bad_configured_path_opens_settings_without_downloading(
    window, monkeypatch, tmp_path
):
    opened, downloaded = [], []
    monkeypatch.setattr(window, "_open_settings", lambda: opened.append(1))
    monkeypatch.setattr(window, "_download_adb_from_settings", lambda: downloaded.append(1))
    window._adb_path_setting = str(tmp_path / "nowhere" / "adb.exe")

    window._get_adb()

    assert (opened, downloaded) == ([1], [])
    assert "nowhere" in window.statusBar().currentMessage()


def test_get_adb_with_no_configured_path_downloads(window, monkeypatch):
    opened, downloaded = [], []
    monkeypatch.setattr(window, "_open_settings", lambda: opened.append(1))
    monkeypatch.setattr(window, "_download_adb_from_settings", lambda: downloaded.append(1))
    window._adb_path_setting = ""

    window._get_adb()

    assert (opened, downloaded) == ([], [1])


def test_missing_adb_without_this_pc_says_to_install_it(window, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: False)
    window._adb_missing_reported = False

    window._on_device_list_failed("adb not found", missing=True, user_initiated=False)

    assert window.statusBar().currentMessage() == "Install adb to capture from Android devices."


def test_changing_the_adb_path_checks_for_adb_again(window, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)
    window.refresh_devices(user_initiated=False)
    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: [])
    values = window._collect_settings()
    values["adb_path"] = "somewhere/adb"

    window._apply_settings_values(values)

    assert window.adb_status.isHidden()


def _stream_while_adb_is_missing(window, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.ui import adb_setup_flow

    monkeypatch.setattr(mw, "list_devices", _fail_with_missing_adb)
    window.refresh_devices(user_initiated=False)
    window._set_streaming_controls()
    prompts = []
    monkeypatch.setattr(adb_setup_flow, "ask_adb_setup", lambda _p: prompts.append(1) or "later")
    monkeypatch.setattr(window, "_adb_setup_asked", False)
    return prompts


def test_stop_finds_an_adb_that_appeared_while_streaming(window, monkeypatch):
    import zlog.ui.main_window as mw

    prompts = _stream_while_adb_is_missing(window, monkeypatch)
    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: [])

    window.stream_btn.click()

    assert window.adb_status.isHidden()
    assert prompts == []


def test_stop_with_adb_still_missing_stays_quiet(window, monkeypatch):
    prompts = _stream_while_adb_is_missing(window, monkeypatch)

    window.stream_btn.click()

    assert not window.adb_status.isHidden()
    assert window.statusBar().currentMessage() == "Stopped."
    assert prompts == []


def test_stop_does_not_run_adb_when_it_was_not_missing(window, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: [])
    window.refresh_devices(user_initiated=False)
    ran = []
    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: ran.append(1) or [])
    window._set_streaming_controls()

    window.stream_btn.click()

    assert ran == []


def test_closing_the_window_does_not_look_for_adb(window, monkeypatch):
    import zlog.ui.main_window as mw

    _stream_while_adb_is_missing(window, monkeypatch)
    ran = []
    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: ran.append(1) or [])

    window.close()

    assert ran == []
