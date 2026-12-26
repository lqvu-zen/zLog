"""The header's icon set, drawn on a 24-unit grid and tinted from theme tokens."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

SHAPES: dict[str, str] = {
    "play": '<path d="M7 5v14l12-7z" fill="{c}"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" fill="{c}"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M19.5 3v4.5H15"/>',
    "clear": '<path d="M6 6l12 12M18 6L6 18"/>',
    "to-top": '<path d="M5 4h14M12 20V9M7 14l5-5 5 5"/>',
    "to-latest": '<path d="M5 20h14M12 4v11M7 10l5 5 5-5"/>',
    "chevron-left": '<path d="M15 6l-6 6 6 6"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "dot": '<circle cx="12" cy="12" r="5" fill="{c}"/>',
}

_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
)

_SCALES = (1, 2, 3)


def _pixmap(name: str, color: str, size: int, scale: int) -> QPixmap:
    source = _SVG.replace("{body}", SHAPES[name]).replace("{c}", color)
    renderer = QSvgRenderer(QByteArray(source.encode("utf-8")))
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(scale)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def icon(name: str, color: str, size: int, disabled_color: str | None = None) -> QIcon:
    result = QIcon()
    for scale in _SCALES:
        result.addPixmap(_pixmap(name, color, size, scale), QIcon.Normal)
        if disabled_color:
            result.addPixmap(_pixmap(name, disabled_color, size, scale), QIcon.Disabled)
    return result
