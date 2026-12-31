"""Color themes for zLog — the data lives in `core/theme.py` (Qt-free, so a
custom theme can be validated without a display); this module adds the
Qt-facing pieces: QSS generation and mutating the registry with a user's
custom theme.

The model turns the per-level hex values into `QColor`; `main_window` applies
`build_stylesheet` to the `QApplication`. Keeping colors in `core/` means no
widget hard-codes a hex value.
"""

from __future__ import annotations

from zlog.core.theme import (
    BUILTIN_THEME_NAMES,
    DARK,
    LIGHT,
    MONOKAI,
    SOLARIZED_DARK,
    THEMES,
    Theme,
)

__all__ = [
    "BUILTIN_THEME_NAMES",
    "DARK",
    "LIGHT",
    "MONOKAI",
    "SOLARIZED_DARK",
    "SPACING_MD",
    "SPACING_SM",
    "THEMES",
    "Theme",
    "build_stylesheet",
    "register_theme",
]

SPACING_SM = 4
SPACING_MD = 10


def register_theme(theme: Theme) -> None:
    """Add or replace a custom theme in `THEMES` at runtime. Built-in themes
    can never be overwritten this way — raises `ValueError` if `theme.name`
    collides with one (the theme editor is expected to reject that name
    before ever calling this)."""
    if theme.name in BUILTIN_THEME_NAMES:
        raise ValueError(f"{theme.name!r} is a built-in theme name")
    THEMES[theme.name] = theme


def _arrow_fill(color: str, *, up: bool) -> str:
    apex = "cx:0.5, cy:0, angle:225" if up else "cx:0.5, cy:1, angle:45"
    return (
        f"qconicalgradient({apex}, stop:0 {color}, stop:0.25 {color},"
        " stop:0.2501 transparent, stop:1 transparent)"
    )


def _field_rules(theme: Theme) -> str:
    down = _arrow_fill(theme.text, up=False)
    down_disabled = _arrow_fill(theme.muted, up=False)
    up = _arrow_fill(theme.text, up=True)
    up_disabled = _arrow_fill(theme.muted, up=True)
    return (
        f"QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{ background-color: {theme.base};\n"
        f"    color: {theme.text}; border: 1px solid {theme.field_border};\n"
        f"    border-radius: {theme.radius}px; padding: 3px 4px; }}\n"
        f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{\n"
        f"    border: 2px solid {theme.focus_border}; padding: 2px 3px; }}\n"
        f"QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled,\n"
        f"QPlainTextEdit:disabled {{ color: {theme.muted}; }}\n"
        f"QComboBox QLineEdit, QSpinBox QLineEdit,\n"
        f"QComboBox QLineEdit:focus, QSpinBox QLineEdit:focus {{\n"
        f"    border: none; padding: 0; background: transparent; }}\n"
        f"QComboBox::drop-down {{ border: none; width: 18px; }}\n"
        f"QSpinBox::up-button, QSpinBox::down-button {{ border: none;\n"
        f"    background: transparent; width: 16px; }}\n"
        f"QComboBox::down-arrow, QSpinBox::down-arrow {{ image: none; width: 8px; height: 4px;\n"
        f"    background: {down}; }}\n"
        f"QComboBox::down-arrow:disabled, QSpinBox::down-arrow:disabled {{\n"
        f"    background: {down_disabled}; }}\n"
        f"QSpinBox::up-arrow {{ image: none; width: 8px; height: 4px; background: {up}; }}\n"
        f"QSpinBox::up-arrow:disabled {{ background: {up_disabled}; }}\n"
    )


def _text_button_rules(theme: Theme) -> str:
    return (
        f"QDialog QPushButton {{ border-radius: {theme.radius}px; }}\n"
        f"QPushButton#linkButton {{ background: transparent; color: {theme.text};\n"
        f"    text-decoration: underline; border: 1px solid transparent;\n"
        f"    border-radius: {theme.radius}px; padding: 4px; }}\n"
        f"QPushButton#detailHeader {{ background-color: {theme.header}; color: {theme.text};\n"
        f"    text-align: left; border: 1px solid transparent;\n"
        f"    border-radius: {theme.radius}px; padding: 4px; }}\n"
        f"QPushButton#linkButton:hover, QPushButton#detailHeader:hover {{\n"
        f"    background-color: {theme.button_hover}; }}\n"
        f"QPushButton#linkButton:pressed, QPushButton#detailHeader:pressed {{\n"
        f"    background-color: {theme.button_pressed}; }}\n"
        f"QPushButton#linkButton:focus, QPushButton#detailHeader:focus {{\n"
        f"    border-color: {theme.focus_border}; }}\n"
        f"QPushButton#linkButton:disabled, QPushButton#detailHeader:disabled {{\n"
        f"    color: {theme.muted}; }}\n"
    )


def _header_rules(theme: Theme) -> str:
    quiet = "#headerBar QPushButton", "#headerBar QToolButton"
    nav = "#headerBar #matchNav QToolButton"
    primary = "#headerBar QPushButton#primaryButton"

    def both(state: str = "") -> str:
        return ", ".join(f"{selector}{state}" for selector in quiet)

    return (
        f"{both()} {{ background: transparent; color: {theme.text};\n"
        f"    border: 1px solid transparent; padding: 3px 10px; }}\n"
        f"{both(':hover')} {{ background-color: {theme.button_hover}; }}\n"
        f"{both(':pressed')} {{ background-color: {theme.button_pressed}; }}\n"
        f"{both(':focus')} {{ border-color: {theme.focus_border}; }}\n"
        f"{both(':disabled')} {{ color: {theme.muted}; }}\n"
        f"#headerBar QToolButton:checked {{ border-bottom: 2px solid {theme.accent};\n"
        f"    padding-bottom: 2px; }}\n"
        f"#headerBar QLineEdit QToolButton, #headerBar QLineEdit QToolButton:hover,\n"
        f"#headerBar QLineEdit QToolButton:pressed {{ background: transparent; border: none;\n"
        f"    padding: 0; }}\n"
        f"{primary} {{ background-color: {theme.accent}; color: {theme.accent_text};\n"
        f"    border: 1px solid {theme.accent}; padding: 3px 10px; }}\n"
        f"{primary}:hover {{ background-color: {theme.accent_hover};\n"
        f"    border-color: {theme.accent_hover}; }}\n"
        f"{primary}:pressed {{ background-color: {theme.accent_hover};\n"
        f"    border: 1px solid {theme.accent_text}; }}\n"
        f"{primary}:focus {{ border: 2px solid {theme.accent_text}; padding: 2px 9px; }}\n"
        f"{primary}:focus:pressed {{ border: 3px solid {theme.accent_text}; padding: 1px 8px; }}\n"
        f"{primary}:disabled {{ background: transparent; color: {theme.muted};\n"
        f"    border: 1px solid {theme.muted}; }}\n"
        f"#matchNav, #matchNav QLabel {{ background: transparent; }}\n"
        f"#matchNav QLabel#matchCount {{ color: {theme.meta_text}; }}\n"
        f"{nav} {{ background: transparent; border: 1px solid transparent; padding: 0; }}\n"
        f"{nav}:hover {{ background-color: {theme.button_hover}; }}\n"
        f"{nav}:pressed {{ background-color: {theme.button_pressed}; }}\n"
        f"{nav}:focus {{ border-color: {theme.focus_border}; }}\n"
        f"QFrame#symbolsPopup {{ border: 1px solid {theme.field_border}; }}\n"
        f"QFrame#symbolsPopup QPushButton:focus,\n"
        f"QFrame#symbolsPopup QCheckBox::indicator:focus {{\n"
        f"    border: 1px solid {theme.focus_border}; }}\n"
        f"QFrame#symbolsPopup QCheckBox::indicator:checked:focus {{ width: 12px; height: 12px;\n"
        f"    border: 2px solid {theme.selection_text}; }}\n"
    )


def build_stylesheet(theme: Theme) -> str:
    """Return app-wide QSS for the given theme."""
    return (
        f"QWidget {{ background-color: {theme.window}; color: {theme.text}; }}\n"
        f"QTableView {{ background-color: {theme.base}; color: {theme.text};\n"
        f"    alternate-background-color: {theme.alt_base};\n"
        f"    gridline-color: {theme.header}; }}\n"
        # The unconditional `color` above only applies to unselected, unhovered
        # cells — without explicit hover/selected rules, the background those
        # states get isn't guaranteed to pair legibly with that text color.
        # Hover is listed first so :selected wins (source order) when a row is
        # both hovered and selected at once.
        f"QTableView::item:hover {{ background-color: {theme.row_hover_bg};\n"
        f"    color: {theme.text}; }}\n"
        f"QTableView::item:selected {{ background-color: {theme.selection_bg};\n"
        f"    color: {theme.selection_text}; }}\n"
        f"QHeaderView::section {{ background-color: {theme.header}; color: {theme.text};\n"
        f"    border: 0px; padding: 2px 6px; }}\n"
        f"{_field_rules(theme)}"
        f"QComboBox QAbstractItemView {{ background-color: {theme.base}; color: {theme.text}; }}\n"
        # Same fixed-color caveat as the table: once the item view has an explicit
        # `color`, Qt stops swapping it for the highlighted row, so the OS-painted
        # highlight background can clash with it. Pin both states to the same
        # tokens the log table uses (hover first so :selected wins on source order),
        # so a dropdown item stays legible regardless of the OS accent color.
        f"QComboBox QAbstractItemView::item:hover {{ background-color: {theme.row_hover_bg};\n"
        f"    color: {theme.text}; }}\n"
        f"QComboBox QAbstractItemView::item:selected {{ background-color: {theme.selection_bg};\n"
        f"    color: {theme.selection_text}; }}\n"
        # A stylesheet background-color disables Qt's automatic hover/pressed
        # variation, so both states need an explicit rule or clicking a button
        # gives no visual feedback at all. The border also gets its own color
        # (rather than matching the fill) so buttons read as bordered controls
        # at rest, not flat rectangles.
        f"QPushButton {{ background-color: {theme.header}; color: {theme.text};\n"
        f"    border: 1px solid {theme.muted}; padding: 3px 10px; }}\n"
        f"QPushButton:hover {{ background-color: {theme.button_hover}; }}\n"
        f"QPushButton:pressed {{ background-color: {theme.button_pressed}; }}\n"
        f"QPushButton:disabled {{ color: {theme.muted}; }}\n"
        f"{_text_button_rules(theme)}"
        f"{_header_rules(theme)}"
        # A bare QTabBar (no QTabWidget pane) renders its selected tab as a
        # floating bordered pill in the native style — which looks like a stray
        # text box when there's only one tab. Flatten tabs to an underline style
        # (transparent tab, accent bottom-border when selected) so one tab reads
        # as a plain label and many tabs read as a clean strip.
        f"QTabBar {{ border: none; }}\n"
        f"QTabBar::tab {{ background: transparent; color: {theme.muted};\n"
        f"    border: none; border-bottom: 2px solid transparent; padding: 4px 12px; }}\n"
        f"QTabBar::tab:selected {{ color: {theme.text};\n"
        f"    border-bottom: 2px solid {theme.selection_bg}; }}\n"
        f"QTabBar::tab:hover {{ color: {theme.text}; }}\n"
        # The new-tab (+) button sits in the tab strip, so it's flat too — a
        # bordered button there would reintroduce the boxy look we just removed.
        f"QPushButton#newTabButton {{ border: none; background: transparent;\n"
        f"    color: {theme.muted}; padding: 0; font-weight: bold; }}\n"
        f"QPushButton#newTabButton:hover {{ color: {theme.text};\n"
        f"    background-color: {theme.button_hover}; }}\n"
        f"QLabel#hintLabel {{ background: transparent; color: {theme.meta_text};\n"
        f"    padding: 4px; }}\n"
        f"QMenuBar, QMenu {{ background-color: {theme.window}; color: {theme.text}; }}\n"
        f"QStatusBar {{ color: {theme.text}; }}\n"
        f"QProgressBar#copyProgress {{ background-color: {theme.window};\n"
        f"    border: 1px solid {theme.field_border}; border-radius: 3px; }}\n"
        f"QProgressBar#copyProgress::chunk {{ background-color: {theme.accent}; }}\n"
        # Styling the indicator's border replaces Qt's native check glyph, so the
        # checked state needs its own look or on/off render as the same empty box.
        # Give unchecked a visible bordered box and fill checked with the selection
        # accent so it's unmistakably on.
        f"QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px;\n"
        f"    border: 1px solid {theme.muted}; background-color: {theme.base}; }}\n"
        f"QCheckBox::indicator:checked {{ background-color: {theme.selection_bg};\n"
        f"    border-color: {theme.selection_bg}; }}\n"
        # The global `QWidget { background-color }` above cascades onto scrollbars and
        # flattens them, so the draggable handle becomes invisible against the groove.
        # Style the handle explicitly (a `muted` thumb over a `header` groove) so it
        # reads as a real scrollbar; the HeatScrollBar still paints its error ticks on
        # top. Hidden arrow buttons keep it clean.
        f"QScrollBar:vertical {{ background: {theme.header}; width: 14px; margin: 0; }}\n"
        f"QScrollBar::handle:vertical {{ background: {theme.muted}; min-height: 28px;\n"
        f"    border-radius: 3px; margin: 1px; }}\n"
        f"QScrollBar::handle:vertical:hover {{ background: {theme.meta_text}; }}\n"
        f"QScrollBar:horizontal {{ background: {theme.header}; height: 14px; margin: 0; }}\n"
        f"QScrollBar::handle:horizontal {{ background: {theme.muted}; min-width: 28px;\n"
        f"    border-radius: 3px; margin: 1px; }}\n"
        f"QScrollBar::handle:horizontal:hover {{ background: {theme.meta_text}; }}\n"
        f"QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}\n"
        f"QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}\n"
    )
