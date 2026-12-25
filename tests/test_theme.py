"""Tests for the color themes. Pure config — no Qt, no display required."""

import pytest

from zlog.core.contrast import MIN_CONTROL_RATIO, ratio
from zlog.core.theme import Theme
from zlog.ui.theme import DARK, LIGHT, THEMES, build_stylesheet, register_theme


def test_themes_present():
    assert set(THEMES) == {"Light", "Dark", "Solarized Dark", "Monokai"}


def test_every_theme_has_complete_hex_palette():
    # Adding a theme is easy to get wrong; assert every color field on every theme
    # is a 7-char hex so a typo can't ship a broken (blank/short) color.
    hex_fields = (
        "window text base alt_base header muted meta_text search_error "
        "search_highlight inline_match bookmark button_hover button_pressed "
        "selection_bg selection_text row_hover_bg field_border focus_border"
    ).split()
    for theme in THEMES.values():
        for field in hex_fields:
            c = getattr(theme, field)
            assert c.startswith("#") and len(c) == 7, (theme.name, field, c)


def test_level_colors_are_hex():
    for theme in THEMES.values():
        for level in ("W", "E", "F"):
            color = theme.level_colors[level]
            assert color.startswith("#") and len(color) == 7


def test_search_error_is_hex():
    assert LIGHT.search_error.startswith("#")
    assert DARK.search_error.startswith("#")


def test_stylesheet_contains_theme_colors():
    qss = build_stylesheet(DARK)
    assert DARK.window in qss
    assert DARK.base in qss
    assert "QTableView" in qss


def test_search_highlight_is_hex():
    for theme in THEMES.values():
        assert theme.search_highlight.startswith("#") and len(theme.search_highlight) == 7


def test_bookmark_is_hex():
    for theme in THEMES.values():
        assert theme.bookmark.startswith("#") and len(theme.bookmark) == 7


def test_selection_colors_are_hex_and_styled():
    for theme in THEMES.values():
        assert theme.selection_bg.startswith("#") and len(theme.selection_bg) == 7
        assert theme.selection_text.startswith("#") and len(theme.selection_text) == 7
    qss = build_stylesheet(DARK)
    assert "QTableView::item:selected" in qss
    assert DARK.selection_bg in qss
    assert DARK.selection_text in qss


def test_row_hover_is_hex_and_styled_before_selected():
    for theme in THEMES.values():
        assert theme.row_hover_bg.startswith("#") and len(theme.row_hover_bg) == 7
    qss = build_stylesheet(DARK)
    assert "QTableView::item:hover" in qss
    assert DARK.row_hover_bg in qss
    # Hover must come first so :selected wins (source order) when a row is
    # both hovered and selected.
    assert qss.index("::item:hover") < qss.index("::item:selected")


def test_level_text_colors():
    for theme in THEMES.values():
        for level in ("V", "D", "I", "W", "E", "F"):
            c = theme.level_text[level]
            assert c.startswith("#") and len(c) == 7


def test_scrollbar_handle_is_styled():
    # The global QWidget background flattens native scrollbars, so the handle must be
    # styled explicitly or it's invisible (see "I can't see the scroller").
    for theme in THEMES.values():
        qss = build_stylesheet(theme)
        assert "QScrollBar::handle:vertical" in qss
        assert "QScrollBar::handle:horizontal" in qss
        assert theme.muted in qss  # the handle thumb color


def test_register_theme_adds_to_themes():
    custom = Theme(**{**vars(LIGHT), "name": "My Custom"})
    try:
        register_theme(custom)
        assert THEMES["My Custom"] is custom
    finally:
        THEMES.pop("My Custom", None)


def test_register_theme_rejects_builtin_name():
    imposter = Theme(**{**vars(LIGHT), "name": "Dark"})
    with pytest.raises(ValueError):
        register_theme(imposter)
    assert THEMES["Dark"] is DARK  # the real one, untouched


def test_checkbox_indicator_has_checked_state():
    # Styling the indicator border replaces Qt's native check glyph, so the
    # checked state must be styled explicitly or on/off look identical.
    for theme in THEMES.values():
        qss = build_stylesheet(theme)
        assert "QCheckBox::indicator" in qss
        assert "QCheckBox::indicator:checked" in qss
        assert theme.selection_bg in qss  # checked fill uses the accent


@pytest.mark.parametrize("theme", THEMES.values(), ids=lambda theme: theme.name)
@pytest.mark.parametrize("border", ["field_border", "focus_border"])
@pytest.mark.parametrize("background", ["window", "base"])
def test_field_borders_stand_out_in_every_theme(theme, border, background):
    assert ratio(getattr(theme, border), getattr(theme, background)) >= MIN_CONTROL_RATIO


@pytest.mark.parametrize("theme", THEMES.values(), ids=lambda theme: theme.name)
def test_stylesheet_paints_the_field_border_and_focus_border(qapp, theme):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (
        QComboBox,
        QLineEdit,
        QPlainTextEdit,
        QSpinBox,
        QVBoxLayout,
        QWidget,
    )

    previous = qapp.styleSheet()
    window = QWidget()
    window.setFocusPolicy(Qt.StrongFocus)
    layout = QVBoxLayout(window)
    fields = [QLineEdit(), QComboBox(), QSpinBox(), QPlainTextEdit()]
    for field in fields:
        layout.addWidget(field)
    window.resize(300, 300)
    try:
        qapp.setStyleSheet(build_stylesheet(theme))
        window.show()
        window.activateWindow()
        for field in fields:
            window.setFocus()
            qapp.processEvents()
            middle = field.width() // 2
            assert field.grab().toImage().pixelColor(middle, 0) == QColor(theme.field_border)
            field.setFocus()
            qapp.processEvents()
            focused = field.grab().toImage()
            assert focused.pixelColor(middle, 0) == QColor(theme.focus_border)
            assert focused.pixelColor(middle, 1) == QColor(theme.focus_border)
    finally:
        window.close()
        qapp.setStyleSheet(previous)


def test_invalid_regex_tint_keeps_the_field_border(qapp):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QLineEdit

    previous = qapp.styleSheet()
    field = QLineEdit()
    field.resize(200, 30)
    try:
        qapp.setStyleSheet(build_stylesheet(DARK))
        field.setStyleSheet(f"QLineEdit {{ background-color: {DARK.search_error}; }}")
        image = field.grab().toImage()
        assert image.pixelColor(100, 0) == QColor(DARK.field_border)
        assert image.pixelColor(100, 15) == QColor(DARK.search_error)
    finally:
        qapp.setStyleSheet(previous)
