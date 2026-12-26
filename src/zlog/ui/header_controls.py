"""The header's own widgets: icon buttons, Start/Stop, match navigation and Symbols."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStyle, QToolButton, QWidget

from zlog.ui.icons import icon
from zlog.ui.theme import SPACING_SM, Theme

ICON_BUTTON_WIDTH = 34


def _icon_size(widget: QWidget) -> int:
    return widget.style().pixelMetric(QStyle.PM_SmallIconSize, None, widget)


class IconButton(QPushButton):
    def __init__(self, icon_name: str, tooltip: str, accessible_name: str, parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self.setToolTip(tooltip)
        self.setAccessibleName(accessible_name)
        self.setFixedWidth(ICON_BUTTON_WIDTH)

    def set_theme(self, theme: Theme) -> None:
        size = _icon_size(self)
        self.setIconSize(QSize(size, size))
        self.setIcon(icon(self._icon_name, theme.text, size, theme.muted))


class StreamButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("primaryButton")
        self._streaming = False
        self._theme: Theme | None = None
        self.set_state(False, False)

    @property
    def streaming(self) -> bool:
        return self._streaming

    def set_state(self, streaming: bool, can_start: bool) -> None:
        self._streaming = streaming
        self.setText("Stop" if streaming else "Start")
        self.setToolTip("Stop streaming" if streaming else "Start streaming")
        self.setEnabled(streaming or can_start)
        self._draw_icon()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._draw_icon()

    def _draw_icon(self) -> None:
        if self._theme is None:
            return
        size = _icon_size(self)
        self.setIconSize(QSize(size, size))
        name = "stop" if self._streaming else "play"
        self.setIcon(icon(name, self._theme.accent_text, size, self._theme.muted))

    def _widest(self, hint: QSize) -> QSize:
        metrics = self.fontMetrics()
        widest = max(metrics.horizontalAdvance("Start"), metrics.horizontalAdvance("Stop"))
        return QSize(hint.width() + widest - metrics.horizontalAdvance(self.text()), hint.height())

    def sizeHint(self) -> QSize:
        return self._widest(super().sizeHint())

    def minimumSizeHint(self) -> QSize:
        return self._widest(super().minimumSizeHint())

    def mouseDoubleClickEvent(self, event) -> None:
        event.accept()


class MatchNav(QWidget):
    step_requested = Signal(int)
    resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("matchNav")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setCursor(Qt.ArrowCursor)
        self.label = QLabel()
        self.label.setObjectName("matchCount")
        self.previous_btn = self._chevron("Previous match", "Shift+F3", -1)
        self.next_btn = self._chevron("Next match", "F3", 1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_SM)
        layout.addWidget(self.label)
        layout.addWidget(self.previous_btn)
        layout.addWidget(self.next_btn)
        self.hide()

    def _chevron(self, name: str, key: str, step: int) -> QToolButton:
        button = QToolButton()
        button.setToolTip(f"{name} ({key})")
        button.setAccessibleName(name)
        button.setFocusPolicy(Qt.TabFocus)
        button.clicked.connect(lambda: self.step_requested.emit(step))
        return button

    def set_count(self, text: str) -> None:
        self.label.setText(text)
        self.setVisible(bool(text))
        self.resized.emit()

    def set_theme(self, theme: Theme) -> None:
        size = _icon_size(self)
        for button, name in (
            (self.previous_btn, "chevron-left"),
            (self.next_btn, "chevron-right"),
        ):
            button.setIconSize(QSize(size, size))
            button.setIcon(icon(name, theme.text, size))


class SymbolsButton(QToolButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("Symbols")
        self._theme: Theme | None = None
        self._loaded = ""
        self.set_loaded("")

    def set_loaded(self, summary: str) -> None:
        self._loaded = summary
        self.setAccessibleName("Symbols, loaded" if summary else "Symbols")
        self.setToolTip(summary or "Load a crash mapping or native symbols")
        self._draw_icon()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._draw_icon()

    def _draw_icon(self) -> None:
        if not self._loaded or self._theme is None:
            self.setToolButtonStyle(Qt.ToolButtonTextOnly)
            return
        size = _icon_size(self)
        self.setIconSize(QSize(size, size))
        self.setIcon(icon("dot", self._theme.accent, size))
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
