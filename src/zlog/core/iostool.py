from __future__ import annotations

import os
import socket
from collections.abc import Callable

GO_IOS_VERSION = "1.3.2"
GO_IOS_URL = "https://github.com/danielpaulus/go-ios/releases/download/v1.3.2/go-ios-win.zip"
GO_IOS_SHA256 = "939c6bcaafed183a92afb9f79cc11b1f935fa6389bfc94d3902e3f52c4dff3fe"
GO_IOS_LICENCE = "MIT"
GO_IOS_PAGE = "https://github.com/danielpaulus/go-ios"
APPLE_DEVICES_PAGE = "https://apps.microsoft.com/detail/9np83lwlpz9k"
IOS_PROGRAM = "ios.exe"
DEVICE_SERVICE = ("127.0.0.1", 27015)


def ios_supported(os_name: str) -> bool:
    return os_name == "win32"


def managed_ios_dir(app_data_dir: str) -> str:
    return os.path.join(app_data_dir, "go-ios")


def has_ios_tool(folder: str) -> bool:
    return os.path.isfile(os.path.join(folder, IOS_PROGRAM))


def resolve_ios_tool(setting: str, managed: Callable[[], str | None]) -> tuple[str, str]:
    if setting:
        return setting, "setting"
    folder = managed()
    if folder:
        return folder, "managed"
    return "", "none"


def device_service_ready(address: tuple[str, int] = DEVICE_SERVICE, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection(address, timeout=timeout):
            return True
    except OSError:
        return False
