from __future__ import annotations

import posixpath
import re
import secrets
import shlex
import stat
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import BinaryIO

from zlog.adb.crash_reports import (
    _ADB_MISSING_MESSAGE,
    _DISCONNECTED,
    _DISCONNECTED_MESSAGE,
    _SLOW_MESSAGE,
    _UNAUTHORIZED,
    _UNAUTHORIZED_MESSAGE,
    _kill_and_collect,
)
from zlog.core.applog import get_logger
from zlog.core.device_files import (
    CancelToken,
    DeviceApps,
    DeviceFile,
    DeviceFileError,
    DeviceLocation,
    DevicePlace,
    DeviceToolMissing,
    FileKind,
    FolderListing,
    ItemRefused,
)
from zlog.core.packages import parse_packages

_log = get_logger()

_LIST_SECONDS = 60.0
_EXIT_SECONDS = 2.0
_CHUNK = 64 * 1024
_HEAD = 4096

_PRIVATE_ROOT = "/data/data"
_SHARED_ROOT = "/sdcard/Android/data"
_STORAGE_ROOT = "/sdcard"

_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)*")
_PRIVATE_PATH = re.compile(r"/data/(?:data|user/0)/([^/]+)(?:/(.*))?", re.DOTALL)
_UNKNOWN_APP = re.compile(r"unknown package|is unknown")
_RECORD = re.compile(rb"(?:\A|\n)([0-9a-f]{1,8}) (\d+) (-?\d+) \./")
_MARKER_BYTES = 16
_TRAILER_LENGTH = len("\n") + 2 * _MARKER_BYTES + len(" 255\n")

_MISSING, _WRONG_KIND, _REFUSED, _PARTLY_READ = 41, 42, 43, 44

_FOLDER_FAILURES = {
    _MISSING: "The phone has no such folder, or won't show it.",
    _WRONG_KIND: "This is not a folder.",
    _REFUSED: "The phone refused to open this folder.",
}
_FILE_FAILURES = {
    _MISSING: "The phone has no such file, or won't show it.",
    _WRONG_KIND: "This is not an ordinary file.",
    _REFUSED: "The phone refused to open this file.",
}
_FOLDER_UNREADABLE = "The phone could not read this folder."
_FILE_UNREADABLE = "The phone could not read this file to the end."
_PARTLY_READ_NOTICE = "Some items here could not be read, so this list is incomplete."
_NO_APPS_NOTICE = "The phone's apps could not be listed. Type the app's package name instead."
_BAD_PATH_MESSAGE = "Type a full path that starts with /, such as /sdcard/Download."


class AdbDeviceFileSource:
    takes_paths = True
    places = (
        DevicePlace("private", "App's private files", True),
        DevicePlace("shared", "App's shared files", True),
        DevicePlace("storage", "Device storage", False),
    )

    def __init__(self, serial: str, adb_path: str | Callable[[], str] = "adb"):
        self.device_label = serial
        self._serial = serial
        self._adb_path = adb_path if callable(adb_path) else lambda: adb_path

    def list_apps(self, token: CancelToken) -> DeviceApps:
        output, code = self._run("pm list packages -3 2>/dev/null", "", token)
        names = tuple(
            name
            for name in parse_packages(output.decode("utf-8", "replace"))
            if is_package_name(name)
        )
        return DeviceApps(names, _NO_APPS_NOTICE if code else "")

    def open_place(self, place: DevicePlace, app: str) -> DeviceLocation:
        if not place.needs_app:
            return DeviceLocation(_STORAGE_ROOT)
        _check_package(app)
        if place.id == "shared":
            return DeviceLocation(f"{_SHARED_ROOT}/{app}")
        return DeviceLocation("", app)

    def locate(self, text: str) -> DeviceLocation:
        typed = text.lstrip()
        if not typed.startswith("/") or "\0" in typed:
            raise ItemRefused(_BAD_PATH_MESSAGE)
        path = posixpath.normpath("/" + typed.lstrip("/"))
        private = _PRIVATE_PATH.fullmatch(path)
        if private and is_package_name(private.group(1)):
            return DeviceLocation(private.group(2) or "", private.group(1))
        return DeviceLocation(path)

    def display_path(self, location: DeviceLocation) -> str:
        if not location.app:
            return location.path
        return posixpath.join(_PRIVATE_ROOT, location.app, location.path).rstrip("/")

    def list_folder(self, location: DeviceLocation, token: CancelToken) -> FolderListing:
        script = _list_script(self.display_path(location))
        output, code = self._run(script, location.app, token)
        if code not in (0, _PARTLY_READ):
            raise _refusal(_FOLDER_FAILURES, code, location.app, output, _FOLDER_UNREADABLE)
        entries = parse_listing(output)
        if not entries and (code or output.strip()):
            raise ItemRefused(_FOLDER_UNREADABLE)
        return FolderListing(entries, _PARTLY_READ_NOTICE if code else "")

    def copy_file(
        self,
        location: DeviceLocation,
        target: Path,
        on_bytes: Callable[[int], None],
        token: CancelToken,
    ) -> None:
        script = _copy_script(self.display_path(location))
        file = target.open("xb")
        try:
            with file:
                head, code = self._stream(script, location.app, file, on_bytes, token)
            if code:
                raise _refusal(_FILE_FAILURES, code, location.app, head, _FILE_UNREADABLE)
        except BaseException:
            with suppress(OSError):
                target.unlink(missing_ok=True)
            raise

    def _run(self, script: str, app: str, token: CancelToken) -> tuple[bytes, int]:
        marker = secrets.token_hex(_MARKER_BYTES)
        timed_out = False
        with self._started(_wrap(script, app, marker), token) as proc:
            try:
                output, errors = proc.communicate(timeout=_LIST_SECONDS)
            except subprocess.TimeoutExpired:
                timed_out = True
                output, errors = _kill_and_collect(proc)
        token.raise_if_cancelled()
        body, code = _split_trailer(output, marker)
        if code is None:
            raise _lost(errors, timed_out)
        return body, code

    def _stream(
        self,
        script: str,
        app: str,
        file: BinaryIO,
        on_bytes: Callable[[int], None],
        token: CancelToken,
    ) -> tuple[bytes, int]:
        marker = secrets.token_hex(_MARKER_BYTES)
        head = b""
        pending = b""

        def save(data: bytes) -> None:
            nonlocal head
            if data:
                file.write(data)
                head += data[: _HEAD - len(head)]
                on_bytes(len(data))

        with self._started(_wrap(script, app, marker), token) as proc:
            while chunk := proc.stdout.read1(_CHUNK):
                pending += chunk
                save(pending[:-_TRAILER_LENGTH])
                pending = pending[-_TRAILER_LENGTH:]
            try:
                _rest, errors = proc.communicate(timeout=_EXIT_SECONDS)
            except subprocess.TimeoutExpired:
                _rest, errors = _kill_and_collect(proc)
        token.raise_if_cancelled()
        body, code = _split_trailer(pending, marker)
        if code is None:
            raise _lost(errors, False)
        save(body)
        return head, code

    @contextmanager
    def _started(self, command: str, token: CancelToken) -> Iterator[subprocess.Popen]:
        token.raise_if_cancelled()
        try:
            proc = subprocess.Popen(
                [self._adb_path(), "-s", self._serial, "exec-out", command],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError as exc:
            raise DeviceToolMissing(_ADB_MISSING_MESSAGE) from exc
        except OSError as exc:
            raise DeviceFileError(f"adb could not be started: {exc}") from exc
        try:
            with token.attached(proc.kill):
                yield proc
        except BaseException:
            _kill_and_collect(proc)
            raise


def is_package_name(text: str) -> bool:
    return _PACKAGE.fullmatch(text) is not None


def parse_listing(output: bytes) -> tuple[DeviceFile, ...]:
    records = list(_RECORD.finditer(output))
    ends = [record.start() for record in records[1:]] + [len(output.removesuffix(b"\n"))]
    entries = [
        _device_file(record, output[record.end() : end])
        for record, end in zip(records, ends, strict=False)
    ]
    entries.sort(key=lambda entry: (entry.kind != "folder", entry.name.casefold(), entry.name))
    return tuple(entries)


def _device_file(record: re.Match[bytes], raw_name: bytes) -> DeviceFile:
    kind = _kind(int(record.group(1), 16))
    try:
        name = raw_name.decode("utf-8")
    except UnicodeDecodeError:
        name = raw_name.decode("utf-8", "replace")
        kind = "unreadable"
    return DeviceFile(name, kind, int(record.group(2)), int(record.group(3)))


def _kind(mode: int) -> FileKind:
    if stat.S_ISDIR(mode):
        return "folder"
    if stat.S_ISREG(mode):
        return "file"
    if stat.S_ISLNK(mode):
        return "link"
    return "special"


def _list_script(path: str) -> str:
    return "; ".join(
        [
            f"p={shlex.quote(path)}",
            f'[ -e "$p" ] || exit {_MISSING}',
            f'[ -d "$p" ] || exit {_WRONG_KIND}',
            f'cd -- "$p" 2>/dev/null || exit {_REFUSED}',
            f"[ -r . ] || exit {_REFUSED}",
            "find . -mindepth 1 -maxdepth 1 -exec stat -c '%f %s %Y %n' {} + 2>/dev/null"
            f" || exit {_PARTLY_READ}",
        ]
    )


def _copy_script(path: str) -> str:
    return "; ".join(
        [
            f"p={shlex.quote(path)}",
            f'[ -L "$p" ] && exit {_WRONG_KIND}',
            f'[ -e "$p" ] || exit {_MISSING}',
            f'[ -f "$p" ] || exit {_WRONG_KIND}',
            f'[ -r "$p" ] || exit {_REFUSED}',
            f'cat -- "$p" 2>/dev/null || exit {_PARTLY_READ}',
        ]
    )


def _wrap(script: str, app: str, marker: str) -> str:
    if app:
        _check_package(app)
        command = f"run-as {app} sh -c {shlex.quote(script)} 2>&1"
    else:
        command = f"( {script} )"
    return f"{command}; s=$?; echo; echo {marker} $s"


def _split_trailer(output: bytes, marker: str) -> tuple[bytes, int | None]:
    trailer = re.search(rb"\n%s (\d{1,3})\n\Z" % marker.encode(), output[-_TRAILER_LENGTH:])
    if trailer is None:
        return output, None
    return output[: len(output) - len(trailer.group())], int(trailer.group(1))


def _check_package(app: str) -> None:
    if not is_package_name(app):
        raise ItemRefused(f"“{app}” is not an app's package name, such as com.example.app.")


def _refusal(
    failures: dict[int, str], code: int, app: str, output: bytes, fallback: str
) -> ItemRefused:
    if code in failures:
        return ItemRefused(failures[code])
    if code == _PARTLY_READ:
        return ItemRefused(fallback)
    said = output[:_HEAD].decode("utf-8", "replace").strip()
    loggable = said if failures is _FOLDER_FAILURES else "copying a file"
    _log.warning("Device command failed with %d: %s", code, loggable)
    if app and "not debuggable" in said:
        return ItemRefused(
            "Android opens private files only for debuggable builds, and this build of "
            f"{app} isn't one. Try App's shared files."
        )
    if app and _UNKNOWN_APP.search(said):
        return ItemRefused(f"The phone has no app called {app}.")
    return ItemRefused(failures[_REFUSED] if app else fallback)


def _lost(errors: bytes, timed_out: bool) -> DeviceFileError:
    said = errors.decode("utf-8", "replace").strip()
    if _UNAUTHORIZED.search(said):
        return DeviceFileError(_UNAUTHORIZED_MESSAGE)
    if timed_out and not _DISCONNECTED.search(said):
        return ItemRefused(_SLOW_MESSAGE)
    _log.warning("Device command ended early: %s", said)
    return DeviceFileError(_DISCONNECTED_MESSAGE)
