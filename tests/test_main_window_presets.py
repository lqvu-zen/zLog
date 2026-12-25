"""Filter presets through the window: save, apply, delete, and persist."""

from __future__ import annotations

import pytest


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    return MainWindow()


def _prompt(monkeypatch, name, ok=True):
    from PySide6.QtWidgets import QInputDialog

    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: (name, ok))


def test_save_and_apply_preset(window, monkeypatch):
    # The query bar owns the filter; picking a level folds level:E into the query.
    window.query.setText("/FATAL|ANR/")
    window.level_box.setCurrentIndex(window.level_box.findData("E"))
    assert window.query.text() == "level:E /FATAL|ANR/"
    _prompt(monkeypatch, "Crashes")
    window.save_current_preset()

    assert [p["name"] for p in window._presets] == ["Crashes"]
    saved = window._presets[0]
    assert saved["min_level"] == "E" and saved["query"] == "level:E /FATAL|ANR/"

    # change filters, then re-apply the preset — the query comes back verbatim
    window.query.setText("")
    window._apply_preset(saved)
    assert window.level_box.currentData() == "E"
    assert window.query.text() == "level:E /FATAL|ANR/"
    # ...and the derived search/regex widgets follow from the query.
    assert window.regex_check.isChecked() is True
    assert window.search.text() == "FATAL|ANR"


def test_delete_preset(window, monkeypatch):
    _prompt(monkeypatch, "Temp")
    window.save_current_preset()
    assert window._presets
    window._delete_preset("Temp")
    assert window._presets == []


def test_save_update_button_reflects_state(window, monkeypatch):
    # Fresh, empty query: Save label, disabled (nothing to save).
    window._set_query_text("")
    window._refresh_save_update_button()
    assert window.save_update_btn.text() == "Save filter…"
    assert window.save_update_btn.isEnabled() is False

    # A non-empty unsaved query: still Save, now enabled.
    window.query.setText("tag:Activity")
    assert window.save_update_btn.text() == "Save filter…"
    assert window.save_update_btn.isEnabled() is True

    # Save it via the button -> becomes "Update <name>".
    _prompt(monkeypatch, "Acts")
    window._save_or_update_active()
    assert window.save_update_btn.text() == "Update Acts"
    assert window._active_preset_name == "Acts"


def test_button_update_rewrites_active_preset(window, monkeypatch):
    _prompt(monkeypatch, "P")
    window.query.setText("tag:A")
    window._save_or_update_active()  # creates P, now active
    # edit the query — button stays Update, so the edit can be saved back
    window.query.setText("tag:B -noise")
    assert window.save_update_btn.text() == "Update P"
    window._save_or_update_active()  # Update path
    saved = next(p for p in window._presets if p["name"] == "P")
    assert saved["query"] == "tag:B -noise"  # preset rewritten with the edits


def test_clearing_or_emptying_query_reverts_to_save(window, monkeypatch):
    _prompt(monkeypatch, "P")
    window.query.setText("tag:A")
    window._save_or_update_active()
    assert window.save_update_btn.text() == "Update P"

    window.query.setText("")  # user empties the bar -> detach
    assert window._active_preset_name is None
    assert window.save_update_btn.text() == "Save filter…"

    # re-apply, then Clear filters detaches too
    window._apply_preset(window._presets[0])
    assert window.save_update_btn.text() == "Update P"
    window.clear_filters()
    assert window._active_preset_name is None
    assert window.save_update_btn.text() == "Save filter…"


def test_deleting_active_preset_reverts_to_save(window, monkeypatch):
    _prompt(monkeypatch, "P")
    window.query.setText("tag:A")
    window._save_or_update_active()
    assert window.save_update_btn.text() == "Update P"
    window._delete_preset("P")
    assert window._active_preset() is None
    assert window.save_update_btn.text() == "Save filter…"


def _fake_dialog(monkeypatch, name, query, accepted=True):
    from PySide6.QtWidgets import QDialog

    import zlog.ui.main_window as mw

    class Fake:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Accepted if accepted else QDialog.Rejected

        def get_values(self):
            return (name, query)

    monkeypatch.setattr(mw, "PresetDialog", Fake)


def test_add_preset_from_dialog(window, monkeypatch):
    _fake_dialog(monkeypatch, "Errors", "level:E -Gnss")
    window._add_preset()
    p = next(x for x in window._presets if x["name"] == "Errors")
    assert p["query"] == "level:E -Gnss"
    assert p["min_level"] == "E"  # parsed from the typed query


def test_add_preset_cancel_is_noop(window, monkeypatch):
    _fake_dialog(monkeypatch, "X", "tag:A", accepted=False)
    window._add_preset()
    assert window._presets == []


def test_edit_preset_rewrites_query_keeps_name(window, monkeypatch):
    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("P", query="tag:A"))
    window._rebuild_presets_list()
    _fake_dialog(monkeypatch, "ignored-name", "tag:B -noise")
    window._edit_preset(window._presets[0])
    p = next(x for x in window._presets if x["name"] == "P")
    assert p["query"] == "tag:B -noise" and p["name"] == "P"  # name unchanged by Edit


def test_editing_active_preset_keeps_button_tracking(window, monkeypatch):
    _fake_dialog(monkeypatch, "P", "tag:A")
    window._add_preset()
    window._apply_preset(window._presets[0])  # P is now the active/tracked preset
    assert window.save_update_btn.text() == "Update P"
    _fake_dialog(monkeypatch, "P", "tag:Z")
    window._edit_preset(window._presets[0])
    assert window._active_preset_name == "P"
    assert window.save_update_btn.text() == "Update P"  # still tracked after edit


def test_clone_preset_duplicates_source(window, monkeypatch):
    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("Base", query="tag:A -x"))
    window._rebuild_presets_list()
    # Clone dialog is seeded with the source query; user keeps a distinct name.
    _fake_dialog(monkeypatch, "Base copy", "tag:A -x")
    window._clone_preset(window._presets[0])
    names = {p["name"] for p in window._presets}
    assert names == {"Base", "Base copy"}  # original untouched, a new one added
    clone = next(p for p in window._presets if p["name"] == "Base copy")
    assert clone["query"] == "tag:A -x"


def test_preset_at_falls_back_to_selection(window, monkeypatch):
    from PySide6.QtCore import QPoint

    from zlog.core.presets import make_preset, upsert_preset

    window._presets = upsert_preset([], make_preset("Sel", query="tag:A"))
    window._rebuild_presets_list()
    window.presets_list.setCurrentRow(0)
    # A click that misses any row still resolves to the current selection.
    assert window._preset_at(QPoint(9999, 9999))["name"] == "Sel"


def test_presets_round_trip(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    w1 = MainWindow()
    w1.search.setText("timeout")
    _prompt(monkeypatch, "Net")
    w1.save_current_preset()

    w2 = MainWindow()
    w2._load_and_apply_settings()
    assert [p["name"] for p in w2._presets] == ["Net"]
    assert w2._presets[0]["search"] == "timeout"


def _open(tmp_path, monkeypatch, **settings):
    import json

    from zlog.ui.main_window import MainWindow

    path = tmp_path / "dock.json"
    if settings:
        path.write_text(json.dumps(settings), encoding="utf-8")
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)
    return MainWindow()


def test_dock_is_hidden_on_a_fresh_profile_and_shown_by_the_first_save(window, monkeypatch):
    assert window.presets_dock.isHidden()
    _prompt(monkeypatch, "First")
    window.save_current_preset()
    assert not window.presets_dock.isHidden()
    window._delete_preset("First")
    assert not window.presets_dock.isHidden()


def test_dock_opens_for_an_existing_profile_with_saved_filters(qapp, tmp_path, monkeypatch):
    from zlog.core.presets import make_preset

    w = _open(tmp_path, monkeypatch, filter_presets=[make_preset("Old", query="tag:A")])
    assert not w.presets_dock.isHidden()
    assert w.presets_dock.choice is None


def test_closing_the_dock_survives_a_save_and_a_restart(qapp, tmp_path, monkeypatch):
    w1 = _open(tmp_path, monkeypatch)
    _prompt(monkeypatch, "A")
    w1.save_current_preset()
    w1.presets_dock.close()
    _prompt(monkeypatch, "B")
    w1.save_current_preset()
    assert w1.presets_dock.isHidden()

    w2 = _open(tmp_path, monkeypatch)
    assert [p["name"] for p in w2._presets] == ["A", "B"]
    assert w2.presets_dock.isHidden()


def test_dock_opened_from_the_menu_survives_a_restart_without_presets(qapp, tmp_path, monkeypatch):
    w1 = _open(tmp_path, monkeypatch)
    w1.presets_dock.toggleViewAction().trigger()
    assert not w1.presets_dock.isHidden()
    w1._save_settings()

    w2 = _open(tmp_path, monkeypatch)
    assert not w2.presets_dock.isHidden()
    w2.show()
    w2.presets_dock.toggleViewAction().trigger()
    w2.hide()
    assert w2.presets_dock.isHidden() and w2.presets_dock.choice is False


@pytest.mark.parametrize("junk", ["yes", 1, [], None])
def test_dock_ignores_a_saved_choice_that_is_not_a_bool(qapp, tmp_path, monkeypatch, junk):
    w = _open(tmp_path, monkeypatch, saved_filters_open=junk)
    assert w.presets_dock.choice is None
    assert w.presets_dock.isHidden()


def test_dock_hint_shows_only_while_the_list_is_empty(window, monkeypatch):
    from PySide6.QtCore import Qt

    hint = window.presets_dock.hint
    assert not hint.isHidden()
    assert hint.testAttribute(Qt.WA_TransparentForMouseEvents)
    _prompt(monkeypatch, "A")
    window.save_current_preset()
    assert hint.isHidden()
    window._delete_preset("A")
    assert not hint.isHidden()


def test_dock_is_never_narrower_than_its_title(window):
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QStyle, QStyleOptionDockWidget

    dock = window.presets_dock
    option = QStyleOptionDockWidget()
    dock.initStyleOption(option)
    option.rect = QRect(0, 0, dock.minimumWidth(), 20)
    text = dock.style().subElementRect(QStyle.SE_DockWidgetTitleBarText, option, dock)
    assert text.width() >= dock.fontMetrics().horizontalAdvance("Saved Filters")


def test_first_save_after_launch_sizes_the_dock_once(window, qapp, monkeypatch):
    calls = []
    window.show()
    for _ in range(5):
        qapp.processEvents()
    window._size_docks = lambda: calls.append(True)
    _prompt(monkeypatch, "A")
    window.save_current_preset()
    for _ in range(5):
        qapp.processEvents()
    assert calls == [True]
    window.presets_dock.hide()
    window.presets_dock.show()
    for _ in range(5):
        qapp.processEvents()
    window.hide()
    assert calls == [True]
