"""The header's SVG icons."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QIcon

from zlog.ui.icons import SHAPES, icon


def _solid_colors(result: QIcon, mode=QIcon.Normal) -> set[str]:
    image = result.pixmap(48, 48, mode).toImage()
    return {
        image.pixelColor(x, y).name()
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() == 255
    }


def test_icon_takes_the_given_colors(qapp):
    result = icon("stop", "#ff0000", 16, "#00ff00")

    assert _solid_colors(result) == {"#ff0000"}
    assert _solid_colors(result, QIcon.Disabled) == {"#00ff00"}


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_every_shape_renders_something(qapp, name):
    assert "#ff0000" in _solid_colors(icon(name, "#ff0000", 24))
