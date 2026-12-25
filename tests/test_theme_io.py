import pytest

from zlog.core.theme import LIGHT
from zlog.core.theme_io import is_valid_hex, theme_from_dict, theme_to_dict


def test_is_valid_hex():
    assert is_valid_hex("#fff")
    assert is_valid_hex("#ffFFff")
    assert not is_valid_hex("fff")
    assert not is_valid_hex("#ff")
    assert not is_valid_hex("#gggggg")
    assert not is_valid_hex(123)
    assert not is_valid_hex(None)


def test_round_trip_is_identical():
    data = theme_to_dict(LIGHT)
    rebuilt = theme_from_dict(data, base=LIGHT)
    assert rebuilt == LIGHT


def test_missing_fields_fall_back_to_base():
    data = {"name": "My Theme", "window": "#123456"}  # everything else missing
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.name == "My Theme"
    assert theme.window == "#123456"
    assert theme.text == LIGHT.text
    assert theme.level_colors == LIGHT.level_colors
    assert theme.level_text == LIGHT.level_text


def test_bad_hex_falls_back_per_field():
    data = theme_to_dict(LIGHT)
    data["text"] = "not-a-color"
    data["window"] = "#0000ff"  # valid, kept
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.text == LIGHT.text  # fell back
    assert theme.window == "#0000ff"  # kept


def test_level_dict_falls_back_per_key():
    data = theme_to_dict(LIGHT)
    data["level_colors"] = {"W": "#112233", "E": "garbage"}  # F missing entirely
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.level_colors["W"] == "#112233"
    assert theme.level_colors["E"] == LIGHT.level_colors["E"]
    assert theme.level_colors["F"] == LIGHT.level_colors["F"]


def test_non_dict_input_falls_back_entirely():
    theme = theme_from_dict("not a dict", base=LIGHT)
    assert theme == LIGHT


def test_non_dict_level_field_falls_back_entirely():
    data = theme_to_dict(LIGHT)
    data["level_text"] = "oops"
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.level_text == LIGHT.level_text


def test_blank_name_falls_back_to_base_name():
    data = theme_to_dict(LIGHT)
    data["name"] = "   "
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.name == LIGHT.name


def _theme_saved_before_border_tokens(**overrides):
    data = theme_to_dict(LIGHT) | overrides
    for key in ("field_border", "focus_border", "radius"):
        del data[key]
    return data


def test_old_theme_borrows_borders_from_its_own_colors():
    data = _theme_saved_before_border_tokens(muted="#111111", selection_bg="#222222")
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.field_border == "#111111"
    assert theme.focus_border == "#222222"
    assert theme.radius == 6


def test_borders_fall_back_to_base_when_the_borrowed_color_is_bad():
    data = _theme_saved_before_border_tokens(muted="nope", selection_bg=7)
    theme = theme_from_dict(data, base=LIGHT)
    assert theme.field_border == LIGHT.field_border
    assert theme.focus_border == LIGHT.focus_border


def test_saved_border_tokens_win_over_the_borrowed_colors():
    data = theme_to_dict(LIGHT) | {
        "muted": "#111111",
        "field_border": "#333333",
        "focus_border": "#444",
        "radius": 0,
    }
    theme = theme_from_dict(data, base=LIGHT)
    assert (theme.field_border, theme.focus_border, theme.radius) == ("#333333", "#444", 0)


@pytest.mark.parametrize("radius", ["x", True, -1, 2.5, None])
def test_bad_radius_falls_back_to_base(radius):
    theme = theme_from_dict(theme_to_dict(LIGHT) | {"radius": radius}, base=LIGHT)
    assert theme.radius == 6
    assert type(theme.radius) is int
