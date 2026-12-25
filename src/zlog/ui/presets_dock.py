"""The Saved Filters dock: hidden until there is a filter to list.

Once the user opens or closes the dock themselves, that choice wins over the
default and is what gets saved.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QLabel,
    QListWidget,
    QStyle,
    QStyleOptionDockWidget,
    QVBoxLayout,
    QWidget,
)

EMPTY_HINT = "No saved filters yet.\nType a filter, then Save filter…"


class PresetsDock(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Saved Filters", parent)
        self.setObjectName("presetsDock")
        self.choice: bool | None = None
        self._count = 0

        self.presets_list = QListWidget()
        self.presets_list.setToolTip("Double-click to apply; right-click to Add/Edit/Rename/Delete")
        self.presets_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.preset_preview = QLabel("")
        self.preset_preview.setWordWrap(True)

        self.hint = QLabel(EMPTY_HINT)
        self.hint.setObjectName("hintLabel")
        self.hint.setWordWrap(True)
        self.hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        hint_layout = QVBoxLayout(self.presets_list.viewport())
        hint_layout.setContentsMargins(0, 0, 0, 0)
        hint_layout.addWidget(self.hint, 0, Qt.AlignTop)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(6, 6, 6, 6)
        panel_layout.addWidget(self.presets_list)
        panel_layout.addWidget(self.preset_preview)
        self.setWidget(panel)

        self.toggleViewAction().triggered.connect(self._on_toggle_triggered)
        self._fit_title()
        self.hide()

    def set_count(self, count: int) -> None:
        self._count = count
        self.hint.setVisible(count == 0)
        self._show_if_wanted()

    def restore(self, value) -> None:
        self.choice = value if isinstance(value, bool) else None
        if self.choice is False:
            self.hide()
        else:
            self._show_if_wanted()

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        self.choice = False

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.StyleChange, QEvent.FontChange):
            self._fit_title()

    def _show_if_wanted(self) -> None:
        if self.choice or (self.choice is None and self._count > 0):
            self.show()

    def _on_toggle_triggered(self, checked: bool) -> None:
        if checked:
            self.choice = True

    def _fit_title(self) -> None:
        option = QStyleOptionDockWidget()
        self.initStyleOption(option)
        text = self.style().subElementRect(QStyle.SE_DockWidgetTitleBarText, option, self)
        around_text = option.rect.width() - text.width()
        title = self.fontMetrics().horizontalAdvance(self.windowTitle())
        self.setMinimumWidth(title + around_text)
