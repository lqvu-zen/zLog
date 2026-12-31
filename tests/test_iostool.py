from __future__ import annotations

import socket

from zlog.core.iostool import (
    device_service_ready,
    has_ios_tool,
    ios_supported,
    managed_ios_dir,
    resolve_ios_tool,
)


def test_the_settings_folder_wins_over_a_downloaded_copy():
    assert resolve_ios_tool("C:/tools/go-ios", lambda: "C:/data/go-ios") == (
        "C:/tools/go-ios",
        "setting",
    )


def test_the_downloaded_copy_is_used_when_no_folder_is_set():
    assert resolve_ios_tool("", lambda: "C:/data/go-ios") == ("C:/data/go-ios", "managed")


def test_nothing_is_found_without_a_folder_or_a_download():
    assert resolve_ios_tool("", lambda: None) == ("", "none")


def test_a_folder_has_the_tool_only_when_it_holds_the_program(tmp_path):
    assert has_ios_tool(str(tmp_path)) is False
    (tmp_path / "ios.exe").write_bytes(b"program")
    assert has_ios_tool(str(tmp_path)) is True


def test_the_downloaded_copy_lives_in_its_own_folder_in_the_app_data(tmp_path):
    folder = tmp_path / "go-ios"
    assert managed_ios_dir(str(tmp_path)) == str(folder)


def test_iphone_support_is_windows_only():
    assert ios_supported("win32") is True
    assert ios_supported("linux") is False
    assert ios_supported("darwin") is False


def test_the_device_service_is_ready_only_while_something_listens():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        address = listener.getsockname()
        assert device_service_ready(address) is True
    assert device_service_ready(address) is False
