"""Tests for the Settings dialog (view) and MainWindow apply round-trip."""

from __future__ import annotations

import pytest

_OPTS = dict(
    themes=["Light", "Dark"],
    time_modes=[("Absolute", "absolute"), ("Since start", "since_start"), ("Delta", "delta")],
    tail_options=[("Whole buffer", 0), ("Last 500", 500)],
    buffers=["main", "system", "crash"],
)


def test_dialog_reflects_initial_values(qapp):
    from zlog.ui.settings_dialog import SettingsDialog

    values = {
        "theme": "Dark",
        "font_family": "",
        "font_delta": 3,
        "show_details": False,
        "time_mode": "delta",
        "density": "comfortable",
        "highlight": True,
        "case": True,
        "collapse": True,
        "show_process": True,
        "wrap": True,
        "line_numbers": True,
        "buffers": {"system"},
        "tail": 500,
        "max_rows": 10000,
        "clear_on_start": True,
        "adb_path": "/opt/platform-tools/adb",
        "addr2line_path": "/opt/ndk/addr2line",
        "ios_tool_dir": "C:/tools/go-ios",
        "follow": False,
        "reopen_last": True,
        "autosave": True,
    }
    dlg = SettingsDialog(values, **_OPTS)
    assert dlg.get_values() == values  # every control round-trips its value


def test_dialog_defaults_when_values_missing(qapp):
    from zlog.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog({}, **_OPTS)
    got = dlg.get_values()
    assert got["theme"] == "Light" and got["time_mode"] == "absolute"
    assert got["buffers"] == set() and got["max_rows"] == 0


def test_dialog_accepts_a_custom_buffer_limit(qapp):
    from zlog.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog({"max_rows": 250}, **_OPTS)
    dlg.max_spin.setValue(37500)  # any value, not just the old presets
    assert dlg.get_values()["max_rows"] == 37500


def test_adb_effective_source_shown_when_provided(qapp):
    from PySide6.QtWidgets import QLabel

    from zlog.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog({}, adb_effective=("/opt/adb", "path"), **_OPTS)
    texts = [w.text() for w in dlg.findChildren(QLabel)]
    assert any("/opt/adb" in t and "found on PATH" in t for t in texts)


def test_adb_effective_omitted_by_default(qapp):
    """The 'Currently using' row is opt-in (see bundle-adb.md) — omitted
    entirely when the caller doesn't pass adb_effective."""
    from PySide6.QtWidgets import QLabel

    from zlog.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog({}, **_OPTS)
    texts = [w.text() for w in dlg.findChildren(QLabel)]
    assert not any("found on PATH" in t for t in texts)


def test_adb_effective_label_wraps_and_has_tooltip(qapp):
    """A real adb path routinely overflows the field column width; without
    word-wrap Qt clips it at the widget boundary instead of reflowing (see
    docs/plans/ui-polish-adb-status.md)."""
    from PySide6.QtWidgets import QLabel

    from zlog.ui.settings_dialog import SettingsDialog

    long_path = "C:/Users/Admin/AppData/Local/Android/Sdk/platform-tools/adb.EXE"
    dlg = SettingsDialog({}, adb_effective=(long_path, "path"), **_OPTS)
    label = next(w for w in dlg.findChildren(QLabel) if long_path in w.text())
    assert label.wordWrap() is True
    assert label.toolTip() == long_path


def test_download_adb_button_present_only_when_callback_given(qapp):
    from PySide6.QtWidgets import QPushButton

    from zlog.ui.settings_dialog import SettingsDialog

    with_cb = SettingsDialog({}, on_download_adb=lambda: None, **_OPTS)
    without_cb = SettingsDialog({}, **_OPTS)
    assert any(b.text() == "Download adb…" for b in with_cb.findChildren(QPushButton))
    assert not any(b.text() == "Download adb…" for b in without_cb.findChildren(QPushButton))


def test_download_adb_button_invokes_callback(qapp):
    from PySide6.QtWidgets import QPushButton

    from zlog.ui.settings_dialog import SettingsDialog

    seen = []
    dlg = SettingsDialog({}, on_download_adb=lambda: seen.append(1), **_OPTS)
    btn = next(b for b in dlg.findChildren(QPushButton) if b.text() == "Download adb…")
    btn.click()
    assert seen == [1]


def test_use_downloaded_copy_button_present_only_when_a_managed_path_is_given(qapp):
    from PySide6.QtWidgets import QPushButton

    from zlog.ui.settings_dialog import SettingsDialog

    with_managed = SettingsDialog({}, managed_adb_path="/data/platform-tools/adb", **_OPTS)
    without_managed = SettingsDialog({}, **_OPTS)
    assert any(b.text() == "Use downloaded copy" for b in with_managed.findChildren(QPushButton))
    assert not any(
        b.text() == "Use downloaded copy" for b in without_managed.findChildren(QPushButton)
    )


def test_use_downloaded_copy_button_fills_the_adb_path_field(qapp):
    from PySide6.QtWidgets import QPushButton

    from zlog.ui.settings_dialog import SettingsDialog

    managed = "/data/platform-tools/adb"
    dlg = SettingsDialog({"adb_path": "/usr/local/bin/adb"}, managed_adb_path=managed, **_OPTS)
    assert dlg.get_values()["adb_path"] == "/usr/local/bin/adb"
    btn = next(b for b in dlg.findChildren(QPushButton) if b.text() == "Use downloaded copy")
    btn.click()
    assert dlg.get_values()["adb_path"] == managed


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    return MainWindow()


def test_apply_settings_values_drives_state(window):
    v = window._collect_settings()
    v.update(
        theme="Dark",
        show_process=True,
        collapse=True,
        time_mode="delta",
        max_rows=10000,
        font_delta=2,
        clear_on_start=True,
    )
    window._apply_settings_values(v)
    assert window._theme_name == "Dark"
    assert window.process_action.isChecked() is True
    assert window.collapse_action.isChecked() is True
    assert window._time_actions["delta"].isChecked() is True
    assert window._max_rows == 10000
    assert window._font_delta == 2
    assert window.clear_on_start_action.isChecked() is True


def test_custom_buffer_limit_applies_and_persists(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    w1 = MainWindow()
    v = w1._collect_settings()
    v["max_rows"] = 12345  # an arbitrary, non-preset value
    w1._apply_settings_values(v)
    assert w1._max_rows == 12345
    assert w1._collect_settings()["max_rows"] == 12345

    w2 = MainWindow()
    w2._load_and_apply_settings()
    assert w2._max_rows == 12345  # custom value round-trips across relaunch


def test_settings_survive_relaunch_via_apply(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    w1 = MainWindow()
    v = w1._collect_settings()
    v.update(theme="Dark", show_process=True)
    w1._apply_settings_values(v)  # persists via _save_settings

    w2 = MainWindow()
    w2._load_and_apply_settings()
    assert w2._theme_name == "Dark"
    assert w2.process_action.isChecked() is True


def _menu_walk_labels(menu):
    """All labels reachable by walking a menu (materialize lists to keep the
    PySide QAction/QMenu wrappers alive during traversal)."""
    labels = []
    for act in list(menu.actions()):
        sub = act.menu()
        if sub is not None:
            labels += _menu_walk_labels(sub)
        elif act.text():
            labels.append(act.text())
    return labels


def test_view_menu_decluttered_and_palette_parity(window):
    mb_actions = list(window.menuBar().actions())
    view = next(a.menu() for a in mb_actions if a.text() == "&View")
    view_labels = _menu_walk_labels(view)
    # Preference toggles were moved into the Settings dialog — not in the View menu.
    for gone in ("Show Process Names", "Collapse Repeated Lines", "Absolute", "Case sensitive"):
        assert gone not in view_labels, gone
    # Commands stay in the View menu.
    assert any("Clear F" in t for t in view_labels)  # Clear Filters
    assert any("Tag Summary" in t for t in view_labels)
    file_menu = next(a.menu() for a in mb_actions if a.text() == "&File")
    assert "Settin&gs…" in _menu_walk_labels(file_menu)
    assert not any("gs…" in a.text() for a in mb_actions)
    cmds = [label for label, _ in window._all_commands()]
    assert cmds.count("Settings") == 1
    assert "Collapse Repeated Lines" in cmds
    assert "Absolute" in cmds


def test_wrap_setting_applies_and_persists(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QHeaderView

    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    from zlog.core.models import LogEntry

    w = MainWindow()
    w.model.append_entries([LogEntry("t", "1", "1", "I", "T", "hi")])
    v = w._collect_settings()
    v["wrap"] = True
    w._apply_settings_values(v)
    assert w.log_delegate.wrap is True
    # rows stay Fixed (never ResizeToContents, which was O(n^2) on streaming); only
    # the on-screen rows are grown to content via _fit_visible_rows.
    assert w.table.verticalHeader().sectionResizeMode(0) == QHeaderView.Fixed
    # persists across relaunch
    w2 = MainWindow()
    w2._load_and_apply_settings()
    assert w2.log_delegate.wrap is True


def test_wrap_fits_only_visible_rows_fast(qapp, tmp_path, monkeypatch):
    from zlog.core.models import LogEntry
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_refresh_process_map", lambda self: None)
    w = MainWindow()
    w.resize(900, 600)
    w.show()
    qapp.processEvents()
    v = w._collect_settings()
    v["wrap"] = True
    w._apply_settings_values(v)
    w.model.append_entries([LogEntry("t", "1", "1", "I", "Tg", "word " * 80)])
    w._fit_visible_rows()
    line = w.table.fontMetrics().height()
    assert w.table.rowHeight(0) > line + 4  # the long visible row grew past one line


def test_settings_opens_with_ctrl_comma(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    opened = []
    monkeypatch.setattr(MainWindow, "_open_settings", lambda self: opened.append(True))
    window = MainWindow()
    window.show()
    window.activateWindow()
    qapp.processEvents()

    QTest.keyClick(window, Qt.Key_Comma, Qt.ControlModifier)

    assert opened == [True]


def test_the_iphone_tool_folder_shows_only_where_supported_and_is_always_kept(qapp):
    from PySide6.QtWidgets import QLabel

    from zlog.ui.settings_dialog import SettingsDialog

    for shown in (True, False):
        dlg = SettingsDialog({"ios_tool_dir": "C:/tools/go-ios"}, show_ios_tool=shown, **_OPTS)
        labels = [label.text() for label in dlg.findChildren(QLabel)]
        assert ("iPhone tool folder" in labels) is shown
        assert dlg.ios_tool_dir_edit.isHidden() is not shown
        assert dlg.get_values()["ios_tool_dir"] == "C:/tools/go-ios"


def test_browse_fills_the_iphone_tool_folder(qapp, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from zlog.ui import settings_dialog

    picked = ["D:/apps/go-ios", ""]
    monkeypatch.setattr(
        settings_dialog.QFileDialog, "getExistingDirectory", lambda *a: picked.pop(0)
    )
    dlg = settings_dialog.SettingsDialog({}, show_ios_tool=True, **_OPTS)
    row = dlg.ios_tool_dir_edit.parentWidget().findChildren(QPushButton)
    browse = [button for button in row if button.text() == "Browse…"][-1]
    browse.click()
    assert dlg.get_values()["ios_tool_dir"] == "D:/apps/go-ios"
    browse.click()
    assert dlg.get_values()["ios_tool_dir"] == "D:/apps/go-ios"


def test_the_iphone_tool_folder_survives_a_relaunch(window):
    from zlog.ui.main_window import MainWindow

    values = window._collect_settings()
    assert values["ios_tool_dir"] == ""
    window._apply_settings_values(values | {"ios_tool_dir": "C:/tools/go-ios"})

    relaunched = MainWindow()
    relaunched._load_and_apply_settings()
    assert relaunched._collect_settings()["ios_tool_dir"] == "C:/tools/go-ios"


@pytest.mark.parametrize(("platform", "shown"), [("win32", True), ("linux", False)])
def test_settings_offers_the_iphone_tool_folder_only_on_windows(
    window, monkeypatch, platform, shown
):
    from zlog.ui import main_window

    opened = []
    monkeypatch.setattr(main_window.sys, "platform", platform)
    monkeypatch.setattr(main_window.shutil, "which", lambda name: None)
    monkeypatch.setattr(main_window.SettingsDialog, "exec", lambda self: opened.append(self) and 0)
    window._open_settings()
    assert opened[0].ios_tool_dir_edit.isHidden() is not shown
