"""The Symbols popup and the indicator on its header button."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    window = MainWindow()
    window.show()
    qapp.processEvents()
    yield window
    window.close()


def _loaded(window) -> bool:
    return (
        window.symbols_btn.accessibleName() == "Symbols, loaded"
        and window.symbols_btn.toolButtonStyle() == Qt.ToolButtonTextBesideIcon
    )


def test_indicator_follows_mapping_load_and_remove(window, tmp_path, monkeypatch):
    mapping = tmp_path / "mapping.txt"
    mapping.write_text("com.example.Foo -> a.b:\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: (str(mapping), ""))
    assert not _loaded(window)

    window.load_mapping_btn.click()
    assert _loaded(window)
    assert "mapping.txt" in window.symbols_btn.toolTip()
    assert window.clear_mapping_btn.isEnabled()

    window.clear_mapping_btn.click()
    assert not _loaded(window)
    assert not window.clear_mapping_btn.isEnabled()


def test_indicator_follows_symbols_load_and_remove(window, tmp_path, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a, **_k: str(tmp_path))

    window.load_symbols_btn.click()
    assert _loaded(window)
    assert window.clear_symbols_btn.isEnabled()

    window.clear_symbols_btn.click()
    assert not _loaded(window)


def test_remove_is_disabled_with_nothing_loaded(window):
    assert not window.clear_mapping_btn.isEnabled()
    assert not window.clear_symbols_btn.isEnabled()


@pytest.mark.parametrize(
    "button, dialog, answer",
    [
        ("load_mapping_btn", "getOpenFileName", ("", "")),
        ("load_symbols_btn", "getExistingDirectory", ""),
    ],
)
def test_load_closes_the_popup_before_the_dialog_opens(window, monkeypatch, button, dialog, answer):
    seen = []

    def fake(*_a, **_k):
        seen.append(window.symbols_popup.isVisible())
        return answer

    monkeypatch.setattr(QFileDialog, dialog, fake)
    window.symbols_btn.click()
    assert window.symbols_popup.isVisible()

    getattr(window, button).click()

    assert seen == [False]


def test_escape_closes_the_popup(window):
    window.symbols_btn.click()

    QTest.keyClick(window.load_mapping_btn, Qt.Key_Escape)

    assert not window.symbols_popup.isVisible()


def test_a_mapping_restored_from_settings_shows_the_indicator(window, tmp_path):
    from zlog.ui.main_window import MainWindow

    mapping = tmp_path / "mapping.txt"
    mapping.write_text("com.example.Foo -> a.b:\n", encoding="utf-8")
    window._mapping_path = str(mapping)
    window._save_settings()

    again = MainWindow()

    assert _loaded(again)
