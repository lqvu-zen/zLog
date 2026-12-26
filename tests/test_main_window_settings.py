"""Headless round-trip tests for MainWindow settings persistence.

Guards the exact class of bug the declarative settings table was built to prevent:
a key that saves but doesn't restore (or vice versa). Runs under the offscreen Qt
platform (see conftest.py).
"""

from __future__ import annotations

import pytest

from zlog.core.devices import Device
from zlog.core.settings import DEFAULTS


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)
    return MainWindow()


def set_query(window, text: str) -> None:
    """Set the query bar's text and flush the debounce immediately. Real
    typing is intentionally debounced (see debounce-query-filter.md) so tests
    that simulate a keystroke this way need to force the apply rather than
    wait out the real timer."""
    window.query.setText(text)
    window._apply_query()


def test_specs_cover_exactly_defaults(window):
    keys = {key for key, _get, _set in window._settings_specs()}
    assert keys == set(DEFAULTS)


def test_redact_toggle_drives_maybe_redact(window):
    from zlog.core.models import LogEntry
    from zlog.ui.export_actions import maybe_redact

    entries = [LogEntry("t", "1", "2", "I", "Net", "mail a@b.com")]
    # maybe_redact itself just takes the flag now (see export_actions.py); this
    # test's real job is confirming the checkbox state is what MainWindow feeds
    # it, which the second assert (post-toggle) exercises end to end.
    assert maybe_redact(entries, window.redact_action.isChecked())[0].message == "mail a@b.com"
    window.redact_action.setChecked(True)
    assert maybe_redact(entries, window.redact_action.isChecked())[0].message == "mail [email]"


def test_redact_toggle_drives_maybe_redact_notes():
    from zlog.ui.export_actions import maybe_redact_notes

    notes = ["contact a@b.com", ""]
    assert maybe_redact_notes(notes, False) == notes  # unchanged when the toggle is off
    assert maybe_redact_notes(notes, True) == ["contact [email]", ""]
    assert maybe_redact_notes(None, True) is None  # nothing to redact when there are no notes


def test_settings_round_trip(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)

    devices = [Device("AAA111", "device"), Device("BBB222", "device")]

    w1 = MainWindow()
    w1._populate_devices(devices)
    w1.device_box.setCurrentIndex(1)  # BBB222
    w1.apply_theme("Dark")
    w1._theme_name = "Dark"
    w1.follow_btn.setChecked(False)
    w1.level_box.setCurrentIndex(4)  # E
    w1.regex_check.setChecked(True)
    w1.case_check.setChecked(True)
    w1.details_action.setChecked(False)
    w1.table.setColumnHidden(2, True)  # hide TID
    w1.clear_on_start_action.setChecked(True)
    w1.model.set_tag_color("Boom", "#ff0000")
    w1._last_launch = ("C:\\tools\\app.exe", "--verbose", "C:\\tools")
    w1._save_settings()

    w2 = MainWindow()
    w2._populate_devices(devices)  # picker available before restore, as in real launch
    w2._load_and_apply_settings()

    assert w2._last_launch == ("C:\\tools\\app.exe", "--verbose", "C:\\tools")
    assert w2._theme_name == "Dark"
    assert w2.follow_btn.isChecked() is False
    assert w2.level_box.currentData() == "E"
    assert w2.regex_check.isChecked() is True
    assert w2.case_check.isChecked() is True
    assert w2.details_action.isChecked() is False
    assert w2.table.isColumnHidden(2) is True
    assert w2.clear_on_start_action.isChecked() is True
    assert w2.model.tag_colors().get("Boom", "").lower() == "#ff0000"
    assert w2.device_box.currentData() == "BBB222"


def test_last_launch_stays_none_when_never_launched(window):
    from zlog.ui.main_window import MainWindow

    assert window._last_launch is None
    window._save_settings()
    w2 = MainWindow()
    w2._load_and_apply_settings()
    assert w2._last_launch is None  # not a dict of blank strings


def test_missing_file_falls_back_to_defaults(window):
    # Fresh window, no settings file written yet: defaults applied, no crash.
    window._load_and_apply_settings()
    assert window._theme_name in ("Light", "Dark")
    assert window.follow_btn.isChecked() == DEFAULTS["follow"]


def test_highlight_mode_shows_all_rows(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [LogEntry("t", "1", "1", "I", "T", "boom"), LogEntry("t", "1", "1", "I", "T", "quiet")]
    )
    # Filter mode hides non-matches...
    window.search.setText("boom")
    assert window.proxy.rowCount() == 1
    # ...Highlight mode shows everything while still matching.
    window.search_mode_box.setCurrentIndex(1)  # Highlight
    assert window.proxy.rowCount() == 2


def test_exclude_hides_lines(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "I", "T", "keep me"),
            LogEntry("t", "1", "1", "I", "T", "spammy noise"),
        ]
    )
    set_query(window, "-spammy")  # exclude via the query bar
    assert window.proxy.rowCount() == 1


def test_match_navigation(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "I", "T", "alpha"),
            LogEntry("t", "1", "1", "I", "T", "target one"),
            LogEntry("t", "1", "1", "I", "T", "beta"),
            LogEntry("t", "1", "1", "I", "T", "target two"),
        ]
    )
    window.search_mode_box.setCurrentIndex(1)  # highlight → all rows visible
    window.search.setText("target")
    assert window.match_label.text() == "2 matches"
    window._goto_match(1)
    assert window.table.currentIndex().row() == 1  # first match
    window._goto_match(1)
    assert window.table.currentIndex().row() == 3  # second match
    window._goto_match(1)
    assert window.table.currentIndex().row() == 1  # wraps to first


def test_showing_count_when_filtered(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "I", "T", "keep"),
            LogEntry("t", "1", "1", "I", "T", "drop"),
            LogEntry("t", "1", "1", "I", "T", "keep too"),
        ]
    )
    window._update_counts()
    assert window.count_label.text().startswith("3 lines")
    window.search.setText("keep")  # filters to 2 of 3
    window._update_counts()
    assert window.count_label.text().startswith("Showing 2 of 3 lines")


def test_bookmark_toggle_and_navigation(window):
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", f"line {i}") for i in range(5)])
    # toggle via the action on the current selection
    window.table.setCurrentIndex(window.proxy.index(2, 0))
    window._toggle_bookmark()
    assert window.model.is_bookmarked(2) is True
    # add another and navigate between them
    window.model.toggle_bookmark(4)
    window._goto_bookmark(1)
    assert window.table.currentIndex().row() in (3, 4)  # next bookmark after row 2
    window._clear_bookmarks()
    assert window.model.bookmarked_rows() == []


def test_bookmark_notes_export_alignment(window):
    """docs/plans/bookmark-note-export.md: notes must line up positionally with
    the filtered/selected entries they're exported alongside, and a capture with
    no notes at all must yield None (no `note` column added)."""
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", f"line {i}") for i in range(5)])
    assert window._filtered_notes() is None  # nothing bookmarked yet

    window.model.toggle_bookmark(1)
    window.model.set_bookmark_label(1, "multi\nline note")
    window.model.toggle_bookmark(3)  # bookmarked but left unlabeled

    notes = window._filtered_notes()
    assert notes == ["", "multi\nline note", "", "", ""]

    window.search.setText("line 1")  # filters down to just row 1
    assert window._filtered_notes() == ["multi\nline note"]


def test_edit_bookmark_note_accepts_multiple_lines(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", f"line {i}") for i in range(3)])
    window.model.toggle_bookmark(1)  # bookmarksChanged -> _rebuild_bookmarks_list
    window.bookmarks_list.setCurrentRow(0)

    monkeypatch.setattr(
        QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("line one\nline two", True))
    )
    window._edit_bookmark_note()
    assert window.model.bookmark_label(1) == "line one\nline two"


def test_notes_or_none_helper():
    from zlog.ui.main_window import _notes_or_none

    assert _notes_or_none(["", "", ""]) is None
    assert _notes_or_none(["", "a note", ""]) == ["", "a note", ""]


def test_query_bar_drives_filters(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "E", "Activity", "boom error"),
            LogEntry("t", "1", "1", "I", "Activity", "quiet info"),
            LogEntry("t", "1", "1", "E", "Other", "boom elsewhere"),
        ]
    )
    set_query(window, "level:E tag:Activity boom")
    assert window.proxy.rowCount() == 1  # E + tag Activity + "boom"
    # The query bar is the single source of truth: clearing it also drops the level
    # floor (the dropdown mirrors the query), so every row returns.
    set_query(window, "")
    assert window.level_box.currentData() == "V"
    assert window.proxy.rowCount() == 3
    # Clear Filters is the same full reset.
    window.clear_filters()
    assert window.proxy.rowCount() == 3


def test_typing_in_query_bar_is_debounced(window, qapp):
    """Real keystrokes (plain query.textChanged, not the set_query test helper)
    must not re-filter synchronously — that's the fix for the reported typing
    lag. The filter applies only after the debounce timer fires."""
    from PySide6.QtCore import QDeadlineTimer
    from PySide6.QtTest import QTest

    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "E", "Activity", "boom error"),
            LogEntry("t", "1", "1", "I", "Activity", "quiet info"),
        ]
    )
    for ch in "level:E":  # simulate keystrokes one at a time
        window.query.setText(window.query.text() + ch)
    assert window.proxy.rowCount() == 2  # not applied yet — still debounced
    deadline = QDeadlineTimer(2000)
    while window.proxy.rowCount() != 1 and not deadline.hasExpired():
        QTest.qWait(10)
    assert window.proxy.rowCount() == 1  # now applied


def test_query_bar_debounce_flushes_immediately_on_enter(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "E", "Activity", "boom error"),
            LogEntry("t", "1", "1", "I", "Activity", "quiet info"),
        ]
    )
    window.query.setText("level:E")
    assert window.proxy.rowCount() == 2  # not applied yet
    window.query.returnPressed.emit()  # Enter -> _commit_query_history flushes
    assert window.proxy.rowCount() == 1  # applied immediately, no wait needed


def test_mute_tag(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "I", "GnssHal", "noise a"),
            LogEntry("t", "1", "1", "I", "Activity", "real one"),
        ]
    )
    assert window.proxy.rowCount() == 2
    window._mute_tag("GnssHal")
    assert "-GnssHal" in window.query.text()
    assert window.proxy.rowCount() == 1  # the GnssHal line is hidden
    window._mute_tag("GnssHal")  # idempotent
    assert window.query.text().count("-GnssHal") == 1


def test_query_history(window):
    # Recent queries are still recorded on Enter (persisted), though the query bar
    # now uses the context-aware completer instead of a whole-line history dropdown.
    set_query(window, "level:E boom")
    window._commit_query_history()
    set_query(window, "tag:Activity")
    window._commit_query_history()
    assert window._history[:2] == ["tag:Activity", "level:E boom"]


def test_query_autocomplete_context(window):
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("t", "42", "2", "I", "MyTag", "hi")])
    tags, _procs, pids = window._completion_context()
    assert "MyTag" in tags and "42" in pids


def test_level_multiselect(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "V", "T", "v"),
            LogEntry("t", "1", "1", "W", "T", "w"),
            LogEntry("t", "1", "1", "E", "T", "e"),
            LogEntry("t", "1", "1", "I", "T", "i"),
        ]
    )
    set_query(window, "level:W,E")
    assert window.proxy.rowCount() == 2  # only W and E
    set_query(window, "level:E")  # floor -> E and above (just E here)
    assert window.proxy.rowCount() == 1


def test_log_buffers_persist(window):
    window._buffer_actions["radio"].setChecked(True)
    window._buffer_actions["events"].setChecked(True)
    keys = {k for k, _, _ in window._settings_specs()}
    assert "log_buffers" in keys
    got = next(g for k, g, _ in window._settings_specs() if k == "log_buffers")()
    assert set(got) == {"radio", "events"}


def test_clear_device_buffer_needs_device(window, monkeypatch):
    # No device selected -> guidance message, no crash. On Windows the picker
    # always has at least "This PC" selected by default (see
    # usable-without-adb.md), so _current_serial() is never actually None
    # there — stub it directly rather than trying to reconstruct that state.
    monkeypatch.setattr(window, "_current_serial", lambda: None)
    window._clear_device_buffer()
    assert "device" in window.statusBar().currentMessage().lower()


def test_tail_count_setting(window):
    window._tail_actions[1000].setChecked(True)
    got = next(g for k, g, _ in window._settings_specs() if k == "tail_count")()
    assert got == 1000


def test_max_rows_setting_applies_to_model(window):
    window._max_rows = 50000  # any custom value (no fixed presets anymore)
    keys = {k for k, _, _ in window._settings_specs()}
    assert "max_rows" in keys
    got = next(g for k, g, _ in window._settings_specs() if k == "max_rows")()
    assert got == 50000
    # the restore path also pushes the cap into the model
    setter = next(s for k, _, s in window._settings_specs() if k == "max_rows")
    setter(10000)
    assert window.model._max_rows == 10000


def _no_adb_on_path_or_managed(window, monkeypatch):
    """Isolate `_adb_path()` from whatever this test machine actually has on
    PATH (see core/adbpath.resolve_adb) so these tests are deterministic."""
    import shutil

    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setattr(type(window), "_managed_adb", lambda self: None)


def test_adb_path_defaults_to_plain_adb(window, monkeypatch):
    _no_adb_on_path_or_managed(window, monkeypatch)
    assert window._adb_path_setting == ""
    assert window._adb_path() == "adb"


def test_adb_path_setting_overrides_default(window, monkeypatch):
    _no_adb_on_path_or_managed(window, monkeypatch)
    window._adb_path_setting = "/opt/platform-tools/adb"
    assert window._adb_path() == "/opt/platform-tools/adb"
    got = next(g for k, g, _ in window._settings_specs() if k == "adb_path")()
    assert got == "/opt/platform-tools/adb"
    setter = next(s for k, _, s in window._settings_specs() if k == "adb_path")
    setter("")
    assert window._adb_path_setting == "" and window._adb_path() == "adb"


def test_goto_line_number(window, monkeypatch):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("06-30 10:00:00.000", "1", "1", "I", "T", "a"),
            LogEntry("06-30 10:00:05.000", "1", "1", "I", "T", "b"),
            LogEntry("06-30 10:00:10.000", "1", "1", "I", "T", "c"),
        ]
    )
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText", staticmethod(lambda *a, **k: ("2", True))
    )
    window._open_goto()
    assert window.table.currentIndex().row() == 1  # 1-based line 2


def test_goto_line_number_clamps_out_of_range(window, monkeypatch):
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("06-30 10:00:00.000", "1", "1", "I", "T", "a")])
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText", staticmethod(lambda *a, **k: ("999", True))
    )
    window._open_goto()
    assert window.table.currentIndex().row() == 0  # clamped to the last row


def test_goto_time(window, monkeypatch):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("06-30 10:00:00.000", "1", "1", "I", "T", "a"),
            LogEntry("06-30 10:00:05.000", "1", "1", "I", "T", "b"),
            LogEntry("06-30 10:00:10.000", "1", "1", "I", "T", "c"),
        ]
    )
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("10:00:06", True)),
    )
    window._open_goto()
    assert window.table.currentIndex().row() == 2  # first row at/after 10:00:06


def test_goto_time_past_the_end_selects_last_row(window, monkeypatch):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("06-30 10:00:00.000", "1", "1", "I", "T", "a"),
            LogEntry("06-30 10:00:05.000", "1", "1", "I", "T", "b"),
        ]
    )
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("23:59:59", True)),
    )
    window._open_goto()
    assert window.table.currentIndex().row() == 1


def test_goto_invalid_input_no_op(window, monkeypatch):
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("06-30 10:00:00.000", "1", "1", "I", "T", "a")])
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText",
        staticmethod(lambda *a, **k: ("not a line or time", True)),
    )
    window._open_goto()
    assert window.table.currentIndex().row() == -1  # no selection made


def test_goto_empty_table_no_op(window, monkeypatch):
    monkeypatch.setattr(
        "zlog.ui.main_window.QInputDialog.getText", staticmethod(lambda *a, **k: ("1", True))
    )
    window._open_goto()  # no rows: must not raise
    assert window.table.currentIndex().row() == -1


def test_clear_device_button_no_device(window, monkeypatch):
    # The dedicated device-buffer button exists and, with no device selected,
    # routes through the guarded path (status message, no crash). On Windows
    # the picker always has at least "This PC" (see local-source-in-device-box.md
    # and usable-without-adb.md), so force the platform check off to exercise
    # the genuinely-empty picker regardless of the OS running the test.
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: False)
    assert hasattr(window, "clear_device_btn")
    window._on_device_list_failed(
        "Connect a device and press Refresh (USB debugging on).", missing=False
    )
    window.clear_device_btn.click()
    assert "device" in window.statusBar().currentMessage().lower()


def test_clear_device_button_clears_view(window, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.core.models import LogEntry

    monkeypatch.setattr(mw, "clear_logcat", lambda *a, **k: True)
    # A real adb device (not "This PC") so clear_device_btn is actually enabled —
    # is_local_source gates it off for the local pseudo-device (see
    # local-source-in-device-box.md).
    window._populate_devices([Device("SER123", "device")])
    assert window._current_serial() == "SER123"
    window.model.append_entries([LogEntry("t", "1", "2", "I", "T", "hi")])
    assert window.model.rowCount() == 1
    window.clear_device_btn.click()
    assert window.model.rowCount() == 0  # device clear also empties the view


def test_clear_device_button_keeps_view_on_failure(window, monkeypatch):
    import subprocess

    import zlog.ui.main_window as mw
    from zlog.core.models import LogEntry

    def boom(*a, **k):
        raise subprocess.CalledProcessError(1, "adb")

    monkeypatch.setattr(mw, "clear_logcat", boom)
    monkeypatch.setattr(window, "_current_serial", lambda: "SER123")
    window.model.append_entries([LogEntry("t", "1", "2", "I", "T", "hi")])
    window.clear_device_btn.click()
    assert window.model.rowCount() == 1  # failed clear must not wipe the view


def test_show_narrows_the_presets_dock_once(window, qapp):
    from PySide6.QtCore import Qt

    calls = []
    window.resizeDocks = lambda docks, sizes, orientation: calls.append((docks, sizes, orientation))
    window.resize(1100, 700)
    window.show()
    for _ in range(5):
        qapp.processEvents()
    assert calls == [([window.presets_dock], [160], Qt.Horizontal)]

    # A second show (e.g. un-minimizing) must not re-narrow a user-widened dock.
    window.hide()
    window.show()
    for _ in range(5):
        qapp.processEvents()
    assert calls == [([window.presets_dock], [160], Qt.Horizontal)]  # still just the one call


def test_min_level_dropdown_and_query_stay_in_sync(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "2", "V", "T", "verbose"),
            LogEntry("t", "1", "2", "E", "T", "error"),
        ]
    )
    # pick E via the dropdown -> it mirrors into the query as a level: token
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    assert "level:E" in window.query.text()
    assert window.proxy.rowCount() == 1

    # typing a level: token drives the dropdown the other way
    set_query(window, "level:V")
    assert window.level_box.currentData() == "V"
    assert window.proxy.rowCount() == 2

    # a query with no level token means floor V — the two stay in sync
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    set_query(window, "error")
    assert window.level_box.currentData() == "V"

    # Clear Filters returns the floor to V and shows everything
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    window.clear_filters()
    assert window.level_box.currentData() == "V"
    assert window.proxy.rowCount() == 2


def test_level_dropdown_mirrors_query(window):
    # dropdown -> query
    window.level_box.setCurrentIndex(window.level_box.findData("W"))
    assert window.query.text().startswith("level:W")
    # changing it replaces the old token, keeping other tokens
    set_query(window, "level:W boom")
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    assert "level:E" in window.query.text()
    assert "level:W" not in window.query.text()
    assert "boom" in window.query.text()
    # back to Verbose drops the token entirely
    window.level_box.setCurrentIndex(window.level_box.findData("V"))
    assert "level:" not in window.query.text()


def test_pause_buffers_then_resume_flushes(window):
    from zlog.core.models import LogEntry

    def rows(n):
        return [LogEntry("t", "1", "2", "I", "T", f"l{i}") for i in range(n)]

    window._paused = True
    window.on_batch(rows(3))
    assert window.model.rowCount() == 0  # nothing shown while paused
    assert len(window._pause_buffer) == 3

    window._toggle_pause()  # resume
    assert window._paused is False
    assert window._pause_buffer == []
    assert window.model.rowCount() == 3  # buffered lines flushed in

    # after resume, live batches append normally again
    window.on_batch(rows(2))
    assert window.model.rowCount() == 5


def test_last_time_tracked_and_reconnect_resumes(window, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.core.devices import Device
    from zlog.core.models import LogEntry

    # on_batch remembers the newest real timestamp
    window.on_batch([LogEntry("06-30 12:00:00.000", "1", "2", "I", "T", "a")])
    window.on_batch([LogEntry("06-30 12:00:05.500", "1", "2", "I", "T", "b")])
    assert window._last_time == "06-30 12:00:05.500"

    # simulate a live session whose device dropped
    window._want_stream = True
    window._reconnect_serial = "SER1"
    calls = []
    monkeypatch.setattr(window, "_start_reader", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(mw, "list_devices", lambda *a, **k: [Device("SER1", "device")])

    window._try_reconnect()
    assert window._reconnect_timer.isActive() is False  # stopped once reconnected
    assert calls and calls[0][1].get("since_time") == "06-30 12:00:05.500"


def test_reconnect_waits_while_device_absent(window, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.core.devices import Device

    window._want_stream = True
    window._reconnect_serial = "SER1"
    called = []
    monkeypatch.setattr(window, "_start_reader", lambda *a, **k: called.append(1))
    monkeypatch.setattr(mw, "list_devices", lambda *a, **k: [Device("OTHER", "device")])
    window._try_reconnect()
    assert called == []  # target not back yet -> keep waiting, no restart


def test_stream_ended_ignored_after_user_stop(window):
    sess = window._active
    sess.want_stream = False
    window._on_stream_ended(sess)  # user stopped: must not start reconnect polling
    assert sess.reconnect_timer.isActive() is False


def test_open_recent_tracks_and_dedups(window, tmp_path):
    f = tmp_path / "cap.log"
    f.write_text("06-30 12:00:00.000 1 2 I Tag: hi\n", encoding="utf-8")
    window._load_log_file(str(f))
    assert window.model.rowCount() == 1
    assert window._recent[0] == str(f)
    # reopening moves it to the front without duplicating
    window._load_log_file(str(f))
    assert window._recent.count(str(f)) == 1


def test_open_unrecognized_format_notes_it_in_status(window, tmp_path):
    # Plain text with no logcat-shaped lines: every entry comes back unparsed
    # (level ""), so the status bar should say so rather than silently loading
    # a file whose level/tag/time filters will never do anything.
    f = tmp_path / "plain.txt"
    f.write_text("just some\nplain text\nno timestamps here\n", encoding="utf-8")
    window._load_log_file(str(f))
    assert window.model.rowCount() == 3
    assert "not recognized" in window.statusBar().currentMessage()


def test_open_recognized_format_has_no_unparsed_note(window, tmp_path):
    f = tmp_path / "cap.log"
    f.write_text("06-30 12:00:00.000 1 2 I Tag: hi\n", encoding="utf-8")
    window._load_log_file(str(f))
    assert "not recognized" not in window.statusBar().currentMessage()


def test_open_missing_recent_is_forgotten(window, tmp_path):
    missing = str(tmp_path / "gone.log")
    window._recent = [missing]
    window._load_log_file(missing)  # OSError -> drop it
    assert missing not in window._recent


def test_reopen_last_loads_when_enabled(window, tmp_path):
    f = tmp_path / "s.log"
    f.write_text("06-30 12:00:00.000 1 2 I T: hi\n", encoding="utf-8")
    window._recent = [str(f)]
    window.reopen_last_action.setChecked(True)
    window._maybe_reopen_last()
    assert window.model.rowCount() == 1


def test_reopen_last_noop_when_disabled(window, tmp_path):
    f = tmp_path / "s.log"
    f.write_text("06-30 12:00:00.000 1 2 I T: hi\n", encoding="utf-8")
    window._recent = [str(f)]
    window.reopen_last_action.setChecked(False)
    window._maybe_reopen_last()
    assert window.model.rowCount() == 0


def test_session_save_and_restore(window, tmp_path):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("06-30 12:00:00.000", "1", "2", "I", "Act", "hi"),
            LogEntry("06-30 12:00:01.000", "1", "2", "E", "Boom", "crash"),
        ]
    )
    window.model.set_tag_color("Boom", "#ff0000")
    window.model.toggle_bookmark(1)
    set_query(window, "level:E")
    path = str(tmp_path / "s.zsession")
    from zlog.ui.export_actions import write_session

    write_session(
        path,
        window.model.all_entries(),
        window.query.text(),
        window.model.tag_colors(),
        window.model.bookmarks(),
        window.statusBar().showMessage,
    )

    w2 = type(window)()
    w2._read_session(path)
    assert w2.model.rowCount() == 2
    assert w2.query.text() == "level:E"
    assert w2.model.tag_colors() == {"Boom": "#ff0000"}
    assert w2.model.bookmarked_rows() == [1]
    assert w2.proxy.rowCount() == 1  # level:E restored and applied


def test_autosave_writes_and_rotates(window, tmp_path, monkeypatch):
    from zlog.core.models import LogEntry

    path = tmp_path / "autosave.log"
    monkeypatch.setattr(window, "_autosave_path", lambda: str(path))
    window._autosave_cap = 40  # tiny cap to force a rollover
    window.autosave_action.setChecked(True)

    def batch(msg):
        window._autosave([LogEntry("06-30 12:00:00.000", "1", "2", "I", "T", msg)])

    batch("first line long enough to pass the tiny cap")
    assert path.exists()
    batch("second line also long enough to roll over")
    assert (tmp_path / "autosave.1.log").exists()  # rotated the first write out


def test_autosave_off_writes_nothing(window, tmp_path, monkeypatch):
    from zlog.core.models import LogEntry

    path = tmp_path / "autosave.log"
    monkeypatch.setattr(window, "_autosave_path", lambda: str(path))
    window.autosave_action.setChecked(False)
    window._autosave([LogEntry("t", "1", "2", "I", "T", "x")])
    assert not path.exists()


def test_goto_severity_next_prev_and_wrap(window):
    from zlog.core.models import LogEntry

    window.model.append_entries(
        [
            LogEntry("t", "1", "2", "I", "T", "i0"),
            LogEntry("t", "1", "2", "W", "T", "w1"),
            LogEntry("t", "1", "2", "I", "T", "i2"),
            LogEntry("t", "1", "2", "E", "T", "e3"),
        ]
    )
    window._goto_severity(1)
    assert window.table.currentIndex().row() == 1  # first problem = W
    window._goto_severity(1)
    assert window.table.currentIndex().row() == 3  # next = E
    window._goto_severity(1)
    assert window.table.currentIndex().row() == 1  # wrap back to W
    window._goto_severity(-1)
    assert window.table.currentIndex().row() == 3  # previous wraps to E


def test_splitter_state_roundtrips(window):
    getter = next(g for k, g, _ in window._settings_specs() if k == "splitter_state")
    setter = next(s for k, _, s in window._settings_specs() if k == "splitter_state")
    assert getter() == ""
    window.detail_pane.expand()
    saved = bytes(window._splitter.saveState().toBase64()).decode("ascii")
    setter(saved)  # restores without error
    assert getter() == saved  # round-trips
    setter("")  # empty is a harmless no-op


def test_all_commands_includes_known_labels(window):
    labels = [label for label, _ in window._all_commands()]
    assert "Open Log" in labels
    assert "Tag Summary" in labels
    assert "Save Session" in labels


def test_watch_hits_and_clear(window):
    from zlog.core.models import LogEntry

    window._apply_watch("boom", announce=False)
    hits = window._watch_hits(
        [
            LogEntry("t", "1", "2", "I", "T", "all good"),
            LogEntry("t", "1", "2", "E", "Crash", "boom happened"),
        ]
    )
    assert [h.message for h in hits] == ["boom happened"]
    # clearing disables the watch
    window._apply_watch("", announce=False)
    assert window._watch is None
    assert window._watch_hits([LogEntry("t", "1", "2", "E", "T", "boom")]) == []


def test_run_watch_command_spawns_argv_and_throttles(window, monkeypatch):
    from zlog.core.models import LogEntry

    calls = []
    monkeypatch.setattr(
        "zlog.ui.main_window.subprocess.Popen",
        lambda argv, **kw: calls.append(argv),
    )
    window._watch_command = "notify {tag} {message}"
    window._watch_cmd_last = 0.0
    entry = LogEntry("t", "1", "2", "E", "Crash", "boom")
    window._run_watch_command(entry)
    window._run_watch_command(entry)  # throttled: no second spawn
    assert calls == [["notify", "Crash", "boom"]]


def test_run_watch_command_no_command_does_nothing(window, monkeypatch):
    from zlog.core.models import LogEntry

    calls = []
    monkeypatch.setattr(
        "zlog.ui.main_window.subprocess.Popen",
        lambda argv, **kw: calls.append(argv),
    )
    window._watch_command = ""
    window._run_watch_command(LogEntry("t", "1", "2", "E", "Crash", "boom"))
    assert calls == []


def test_run_watch_command_reports_failure_without_raising(window, monkeypatch):
    from zlog.core.models import LogEntry

    def boom(argv, **kw):
        raise OSError("not found")

    monkeypatch.setattr("zlog.ui.main_window.subprocess.Popen", boom)
    window._watch_command = "missing-exe {message}"
    window._watch_cmd_last = 0.0
    window._run_watch_command(LogEntry("t", "1", "2", "E", "Crash", "boom"))  # must not raise


def test_apply_watch_leaves_command_unchanged_when_not_passed(window):
    window._watch_command = "echo {message}"
    window._apply_watch("newpattern", announce=False)
    assert window._watch_command == "echo {message}"
    window._apply_watch("otherpattern", command="", announce=False)
    assert window._watch_command == ""


# --- webhook (docs/plans/watch-webhook-notify.md) --------------------------


def test_run_watch_webhook_sends_and_throttles(window, monkeypatch):
    import zlog.ui.webhook_sender as ws
    from zlog.core.models import LogEntry

    calls = []
    monkeypatch.setattr(
        ws, "send_webhook", lambda url, payload, on_done: calls.append((url, payload))
    )
    window._watch_webhook = "https://example.com/hook"
    window._webhook_last = 0.0
    entry = LogEntry("t", "1", "2", "E", "Crash", "boom")
    window._run_watch_webhook(entry)
    window._run_watch_webhook(entry)  # throttled: no second POST
    assert len(calls) == 1
    assert calls[0][0] == "https://example.com/hook"
    assert calls[0][1]["message"] == "boom"


def test_run_watch_webhook_no_url_does_nothing(window, monkeypatch):
    import zlog.ui.webhook_sender as ws
    from zlog.core.models import LogEntry

    calls = []
    monkeypatch.setattr(ws, "send_webhook", lambda *a: calls.append(a))
    window._watch_webhook = ""
    window._run_watch_webhook(LogEntry("t", "1", "2", "E", "Crash", "boom"))
    assert calls == []


def test_run_watch_webhook_bounds_in_flight_requests(window, monkeypatch):
    import zlog.ui.webhook_sender as ws
    from zlog.core.models import LogEntry

    on_dones = []
    monkeypatch.setattr(ws, "send_webhook", lambda url, payload, on_done: on_dones.append(on_done))
    window._watch_webhook = "https://example.com/hook"
    window._webhook_last = 0.0
    entry = LogEntry("t", "1", "2", "E", "Crash", "boom")
    window._run_watch_webhook(entry)
    assert window._webhook_pending is True

    window._webhook_last = 0.0  # bypass the time throttle to isolate the in-flight bound
    window._run_watch_webhook(entry)
    assert len(on_dones) == 1  # second call skipped: a request is still pending

    on_dones[0](True, "HTTP 200")  # simulate the async completion
    assert window._webhook_pending is False


def test_apply_watch_leaves_webhook_unchanged_when_not_passed(window):
    window._watch_webhook = "https://example.com/hook"
    window._apply_watch("newpattern", announce=False)
    assert window._watch_webhook == "https://example.com/hook"
    window._apply_watch("otherpattern", webhook="", announce=False)
    assert window._watch_webhook == ""


def test_set_watch_dialog_confirms_new_webhook(window, monkeypatch):
    from PySide6.QtWidgets import QDialog, QMessageBox

    from zlog.ui.watch_dialog import WatchDialog

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Accepted

        def get_values(self):
            return ("boom", "", "https://example.com/hook")

    monkeypatch.setattr("zlog.ui.main_window.WatchDialog", FakeDialog)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    window._set_watch_dialog()
    assert window._watch_webhook == "https://example.com/hook"
    assert isinstance(WatchDialog, type)  # the real class is untouched elsewhere


def test_set_watch_dialog_declined_webhook_keeps_previous(window, monkeypatch):
    from PySide6.QtWidgets import QDialog, QMessageBox

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Accepted

        def get_values(self):
            return ("boom", "", "https://new.example.com/hook")

    window._watch_webhook = "https://old.example.com/hook"
    monkeypatch.setattr("zlog.ui.main_window.WatchDialog", FakeDialog)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    window._set_watch_dialog()
    assert window._watch_webhook == "https://old.example.com/hook"  # declined, unchanged


def test_new_window_is_independent(window):
    from zlog.ui.main_window import MainWindow

    before = len(MainWindow._open_windows)
    window._new_window()
    assert len(MainWindow._open_windows) == before + 1
    w2 = MainWindow._open_windows[-1]
    assert w2 is not window
    assert w2.model is not window.model  # fully independent stack
    w2.close()


def test_tabs_independent_and_concurrent(window):
    from zlog.core.models import LogEntry

    assert window.tab_bar.count() == 1 and len(window._sessions) == 1
    s0 = window._sessions[0]
    window._on_batch(s0, [LogEntry("t", "1", "2", "I", "A", "a")])

    window._new_tab()
    assert window.tab_bar.count() == 2 and window._active_index == 1
    s1 = window._sessions[1]
    assert s1.model is not s0.model  # independent stacks

    # a background tab keeps appending while another is active
    window._on_batch(s0, [LogEntry("t", "1", "2", "E", "A", "bg")])
    window._on_batch(s1, [LogEntry("t", "1", "2", "I", "B", "b")])
    assert s0.model.rowCount() == 2 and s1.model.rowCount() == 1
    assert window.model is s1.model  # active view is tab 1

    window.tab_bar.setCurrentIndex(0)
    assert window.model is s0.model  # switching swaps the visible model


def test_tab_query_is_per_tab(window):
    set_query(window, "level:E")
    window._new_tab()  # saves tab0's query, opens a fresh tab
    assert window.query.text() == ""  # new tab starts unfiltered
    window.tab_bar.setCurrentIndex(0)
    assert window.query.text() == "level:E"  # tab0's query restored


def test_cannot_close_last_tab(window):
    window._close_tab(0)
    assert window.tab_bar.count() == 1  # the last tab is kept


def test_saved_filters_sidebar(window):
    from zlog.core.presets import make_preset

    window._presets = [make_preset("Errors", min_level="E"), make_preset("Boom", search="boom")]
    window._rebuild_presets_menu()  # also refreshes the sidebar list
    assert window.presets_list.count() == 2

    window._on_preset_activated(window.presets_list.item(0))  # "Errors"
    assert window.level_box.currentData() == "E"  # preset sets the level floor

    window.presets_list.setCurrentRow(0)
    window._delete_selected_preset()
    assert window.presets_list.count() == 1
    assert [p["name"] for p in window._presets] == ["Boom"]


def test_add_query_token_filter(window):
    from zlog.core.query import parse_query

    set_query(window, "boom")
    window._add_query_token("level:E")
    assert "level:E" in window.query.text() and "boom" in window.query.text()

    window._add_query_token("level:W")  # same key replaces the previous level
    assert "level:E" not in window.query.text()
    assert parse_query(window.query.text()).level == "W"

    window._add_query_token("tag:Activity")
    assert parse_query(window.query.text()).tag == "Activity"


def test_add_query_token_quotes_spaces(window):
    from zlog.core.query import parse_query

    set_query(window, "")
    window._add_query_token("tag:My Tag")  # spaced value must round-trip
    assert parse_query(window.query.text()).tag == "My Tag"


def test_update_preset_to_current_overwrites(window):
    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("p", min_level="V"))
    window._rebuild_presets_list()
    window.presets_list.setCurrentRow(0)
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    window.search.setText("boom")
    window._update_preset_to_current()
    got = next(x for x in window._presets if x["name"] == "p")
    assert got["min_level"] == "E"
    assert got["search"] == "boom"


def test_rename_preset(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("old", min_level="W"))
    window._rebuild_presets_list()
    window.presets_list.setCurrentRow(0)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("new", True)))
    window._rename_preset()
    names = [x["name"] for x in window._presets]
    assert "new" in names and "old" not in names
    assert next(x for x in window._presets if x["name"] == "new")["min_level"] == "W"


def test_preset_preview_updates_on_selection(window):
    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("p", min_level="E"))
    window._rebuild_presets_list()
    window.presets_list.setCurrentRow(0)
    assert "level:E" in window.preset_preview.text()


def test_preset_resets_level_floor(window):
    from zlog.core.models import LogEntry
    from zlog.core.presets import make_preset

    window.model.append_entries(
        [
            LogEntry("t", "1", "1", "I", "T", "info"),
            LogEntry("t", "1", "1", "E", "T", "err"),
        ]
    )
    window._apply_preset(make_preset("Err", min_level="E"))
    assert window.proxy.rowCount() == 1  # only the E row
    # applying a show-all (V) preset must reset the floor and reveal both rows
    window._apply_preset(make_preset("All", min_level="V"))
    assert window.proxy.rowCount() == 2


def test_preset_saves_and_applies_full_query(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    set_query(window, "tag:ActivityManager -spam")
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("mine", True)))
    window.save_current_preset()
    preset = next(x for x in window._presets if x["name"] == "mine")
    assert preset["query"] == "tag:ActivityManager -spam"
    # Clear, then re-apply: the query bar comes back intact.
    set_query(window, "")
    window._apply_preset(preset)
    assert window.query.text() == "tag:ActivityManager -spam"


def test_legacy_preset_without_query_still_applies(window):
    # A preset saved before the query field existed (only search/package).
    legacy = {
        "name": "old",
        "min_level": "V",
        "search": "boom",
        "regex": False,
        "case": False,
        "package": "com.x",
    }
    window._apply_preset(legacy)
    text = window.query.text()
    assert "boom" in text and "package:com.x" in text


def test_process_column_toggle_and_persist(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)
    # avoid any adb call when the toggle turns on
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)

    w1 = MainWindow()
    assert w1.log_delegate.show_process is False
    w1.process_action.setChecked(True)
    assert w1.log_delegate.show_process is True  # toggle flips the delegate
    w1._save_settings()

    w2 = MainWindow()
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    w2._load_and_apply_settings()
    assert w2.process_action.isChecked() is True
    assert w2.log_delegate.show_process is True


def test_copy_shortcut_scoped_to_table(window):
    from PySide6.QtCore import Qt

    # Ctrl+C is scoped to the table so a selection in the detail pane copies its
    # own text (QPlainTextEdit) instead of triggering the whole-line table copy.
    assert window.copy_action.shortcutContext() == Qt.WidgetWithChildrenShortcut
    assert window.copy_action in window.table.actions()
    assert window.detail.textInteractionFlags() & Qt.TextSelectableByMouse


def test_counts_recompute_is_debounced(window):
    from zlog.core.models import LogEntry

    # A burst of appends must not recompute counts synchronously each time (that was
    # O(n^2) when filtered and froze the UI on Start); it schedules a single recompute.
    window._counts_timer.stop()
    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", f"x{i}") for i in range(5)])
    assert window._counts_timer.isActive()  # coalesced, not run per row
    # firing the debounce still produces the summary
    window._counts_timer.stop()
    window._update_counts()
    assert window.count_label.text()


def test_open_theme_editor_registers_and_applies_custom_theme(window, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from zlog.core.theme import LIGHT
    from zlog.ui.theme import THEMES
    from zlog.ui.theme_editor import ThemeEditorDialog

    custom = LIGHT.__class__(**{**vars(LIGHT), "name": "My Theme", "window": "#123456"})

    def fake_exec(self):
        self.result_theme = custom
        return QDialog.Accepted

    monkeypatch.setattr(ThemeEditorDialog, "exec", fake_exec)
    try:
        window._open_theme_editor()
        assert THEMES["My Theme"] is custom
        assert window._theme_name == "My Theme"
        assert any(t.name == "My Theme" for t in window._custom_themes)
        assert any(
            act.text() == "My Theme" and act.isChecked() for act in window._theme_group.actions()
        )
    finally:
        THEMES.pop("My Theme", None)


def test_custom_theme_round_trips_through_settings(qapp, tmp_path, monkeypatch):
    from zlog.core.theme import LIGHT
    from zlog.ui.main_window import MainWindow
    from zlog.ui.theme import THEMES

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)

    custom = LIGHT.__class__(**{**vars(LIGHT), "name": "Round Trip", "text": "#abcdef"})
    try:
        w1 = MainWindow()
        from zlog.ui.theme import register_theme

        register_theme(custom)
        w1._custom_themes.append(custom)
        w1.apply_theme("Round Trip")
        w1._save_settings()

        THEMES.pop("Round Trip", None)  # simulate a fresh process: registry starts empty

        w2 = MainWindow()  # must not KeyError looking up "Round Trip" in THEMES
        assert w2._theme_name == "Round Trip"
        assert THEMES["Round Trip"].text == "#abcdef"
    finally:
        THEMES.pop("Round Trip", None)


def test_settings_load_skips_custom_theme_colliding_with_builtin(qapp, tmp_path, monkeypatch):
    import json

    from zlog.ui.main_window import MainWindow
    from zlog.ui.theme import DARK, THEMES

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)
    path.write_text(
        json.dumps({"custom_themes": [{"name": "Dark", "window": "#000001"}]}),
        encoding="utf-8",
    )
    w = MainWindow()  # must not crash, and must not clobber the real "Dark"
    assert THEMES["Dark"] is DARK
    assert not any(t.name == "Dark" for t in w._custom_themes)


# --- JSON field auto-detect (docs/plans/json-field-filter.md) ---------------


def test_json_autodetect_toggle_updates_model_and_detail_pane(window):
    from zlog.core.models import LogEntry

    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", '{"status": 200}')])
    window.table.setCurrentIndex(window.proxy.index(0, 0))
    assert "Extracted fields" not in window.detail.toPlainText()

    window.json_autodetect_action.setChecked(True)
    assert "status = 200" in window.detail.toPlainText()

    window.json_autodetect_action.setChecked(False)
    assert "Extracted fields" not in window.detail.toPlainText()


def test_json_autodetect_round_trips_through_settings(window):
    window.json_autodetect_action.setChecked(True)
    window._save_settings()

    from zlog.ui.main_window import MainWindow

    w2 = MainWindow()
    try:
        w2._load_and_apply_settings()
        assert w2.json_autodetect_action.isChecked() is True
        assert w2.model._json_autodetect is True
    finally:
        w2.close()
