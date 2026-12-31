from __future__ import annotations

import errno
import os
import secrets
import threading
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

FileKind = Literal["folder", "file", "link", "special", "unreadable"]

_ILLEGAL_NAME_CHARS = frozenset('<>:"/\\|?*')
_REORDERING_CHARS = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_RESERVED_NAMES = frozenset(
    ["con", "prn", "aux", "nul", "conin$", "conout$"]
    + [f"{port}{digit}" for port in ("com", "lpt") for digit in "0123456789¹²³"]
)
_MAX_NAME = 255
_MAX_SUFFIX = 20
_DISK_FULL_ERRNOS = (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))
_DISK_FULL_WINERRORS = (39, 112, 1295)

_BAD_NAME_MESSAGE = "This name can't be used on a PC."
_DISK_FULL_MESSAGE = "This PC's disk is full. Free some space, then copy again."
_PARTLY_COPIED_MESSAGE = "Some items in this folder could not be read, so they were not copied."
_LINK_MESSAGE = "Links are not copied."
_UNREADABLE_MESSAGE = "zLog can't read this name."
_SPECIAL_MESSAGE = "Special files are not copied."
_CANCELLED_MESSAGE = "Cancelled."


@dataclass(frozen=True, slots=True)
class DeviceLocation:
    path: str
    app: str = ""

    @property
    def parent(self) -> DeviceLocation | None:
        if self.path in ("", "/"):
            return None
        above = self.path.rpartition("/")[0]
        return DeviceLocation(above if self.app else above or "/", self.app)

    def child(self, name: str) -> DeviceLocation:
        if self.app and not self.path:
            return DeviceLocation(name, self.app)
        return DeviceLocation(f"{self.path.rstrip('/')}/{name}", self.app)


@dataclass(frozen=True, slots=True)
class DeviceFile:
    name: str
    kind: FileKind
    size: int = 0
    modified: int = 0


@dataclass(frozen=True, slots=True)
class FolderListing:
    entries: tuple[DeviceFile, ...] = ()
    notice: str = ""


@dataclass(frozen=True, slots=True)
class DeviceApps:
    names: tuple[str, ...] = ()
    notice: str = ""


@dataclass(frozen=True, slots=True)
class DevicePlace:
    id: str
    label: str
    needs_app: bool


@dataclass(frozen=True, slots=True)
class CopyProgress:
    counting: bool
    files_found: int
    files_done: int = 0
    bytes_done: int = 0
    bytes_total: int = 0


@dataclass(frozen=True, slots=True)
class CopyResult:
    saved: tuple[Path, ...] = ()
    files: int = 0
    renamed: int = 0
    problems: tuple[str, ...] = ()
    cancelled: bool = False
    stopped: str = ""


class DeviceFileError(Exception):
    pass


class ItemRefused(DeviceFileError):
    pass


class DeviceToolMissing(DeviceFileError):
    pass


class CopyCancelled(DeviceFileError):
    pass


class CancelToken:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancelled = False
        self._kill: Callable[[], None] | None = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            if self._kill is not None:
                self._kill()

    def raise_if_cancelled(self) -> None:
        with self._lock:
            if self._cancelled:
                raise CopyCancelled(_CANCELLED_MESSAGE)

    @contextmanager
    def attached(self, kill: Callable[[], None]) -> Iterator[None]:
        with self._lock:
            if self._cancelled:
                kill()
                raise CopyCancelled(_CANCELLED_MESSAGE)
            self._kill = kill
        try:
            yield
        finally:
            with self._lock:
                self._kill = None


class DeviceFileSource(Protocol):
    device_label: str
    places: tuple[DevicePlace, ...]
    takes_paths: bool

    def list_apps(self, token: CancelToken) -> DeviceApps: ...

    def open_place(self, place: DevicePlace, app: str) -> DeviceLocation: ...

    def locate(self, text: str) -> DeviceLocation: ...

    def display_path(self, location: DeviceLocation) -> str: ...

    def list_folder(self, location: DeviceLocation, token: CancelToken) -> FolderListing: ...

    def copy_file(
        self,
        location: DeviceLocation,
        target: Path,
        on_bytes: Callable[[int], None],
        token: CancelToken,
    ) -> None: ...


def printable(text: str) -> str:
    return "".join(
        "\ufffd" if _is_control(char) or char in _REORDERING_CHARS else char for char in text
    )


def safe_target(folder: Path, name: str) -> Path:
    if name in ("", ".", "..") or "/" in name or "\0" in name:
        raise ItemRefused(_BAD_NAME_MESSAGE)
    safe = "".join(
        "_" if char in _ILLEGAL_NAME_CHARS or _is_control(char) else char for char in name
    )
    kept = safe.rstrip(". ")
    safe = kept + "_" * (len(safe) - len(kept))
    if safe.partition(".")[0].rstrip(" ").casefold() in _RESERVED_NAMES:
        safe = f"_{safe}"
    return folder / _fitted(safe)


def free_target(target: Path, taken: set[str]) -> Path:
    candidate = target
    number = 1
    while candidate.name.casefold() in taken or os.path.lexists(candidate):
        number += 1
        candidate = target.with_name(_fitted(target.name, f" ({number})"))
    return candidate


def copy_to_pc(
    source: DeviceFileSource,
    parent: DeviceLocation,
    chosen: Sequence[DeviceFile],
    folder: Path,
    on_progress: Callable[[CopyProgress], None],
    token: CancelToken,
) -> CopyResult:
    copy = _PcCopy(source, folder, on_progress, token)
    try:
        copy.look_through(parent, chosen)
        copy.copy_all()
    except CopyCancelled:
        return copy.result(cancelled=True)
    except DeviceFileError as exc:
        if isinstance(exc, DeviceToolMissing) and not copy.saved:
            raise
        return copy.result(stopped=str(exc))
    return copy.result()


@dataclass(slots=True)
class _TargetFolder:
    path: Path | None = None
    taken: set[str] = field(default_factory=set)


@dataclass(frozen=True, slots=True)
class _PlannedItem:
    location: DeviceLocation
    name: str
    safe_name: str
    size: int
    into: _TargetFolder
    creates: _TargetFolder | None = None


class _PcCopy:
    def __init__(
        self,
        source: DeviceFileSource,
        folder: Path,
        on_progress: Callable[[CopyProgress], None],
        token: CancelToken,
    ):
        self.saved: list[Path] = []
        self._source = source
        self._folder = folder
        self._on_progress = on_progress
        self._token = token
        self._plan: list[_PlannedItem] = []
        self._files = 0
        self._bytes_total = 0
        self._bytes_done = 0
        self._renamed = 0
        self._problems: list[str] = []

    def result(self, cancelled: bool = False, stopped: str = "") -> CopyResult:
        return CopyResult(
            saved=tuple(self.saved),
            files=self._files,
            renamed=self._renamed,
            problems=tuple(self._problems),
            cancelled=cancelled,
            stopped=stopped,
        )

    def look_through(self, parent: DeviceLocation, chosen: Sequence[DeviceFile]) -> None:
        root = _TargetFolder(self._folder)
        waiting = [(parent, entry, root) for entry in reversed(chosen)]
        while waiting:
            self._token.raise_if_cancelled()
            above, entry, into = waiting.pop()
            location = above.child(entry.name)
            try:
                item, inside = self._planned(location, entry, into)
            except ItemRefused as exc:
                self._add_problem(location, str(exc))
                continue
            self._plan.append(item)
            if item.creates is None:
                self._files += 1
                self._bytes_total += item.size
            else:
                waiting += [(location, child, item.creates) for child in reversed(inside)]
            self._on_progress(CopyProgress(counting=True, files_found=self._files))

    def copy_all(self) -> None:
        self._report(0)
        for item in self._plan:
            self._token.raise_if_cancelled()
            if item.into.path is None:
                continue
            try:
                if item.creates is None:
                    self._copy_file(item, item.into.path)
                else:
                    self._create_folder(item, item.into.path, item.creates)
            except ItemRefused as exc:
                self._add_problem(item.location, str(exc))
            except OSError as exc:
                if _is_disk_full(exc):
                    raise DeviceFileError(_DISK_FULL_MESSAGE) from exc
                self._add_problem(item.location, _pc_failure(item, exc))
            self._bytes_done += item.size
            self._report(0)

    def _planned(
        self, location: DeviceLocation, entry: DeviceFile, into: _TargetFolder
    ) -> tuple[_PlannedItem, tuple[DeviceFile, ...]]:
        safe_name = safe_target(self._folder, entry.name).name
        if entry.kind == "file":
            return _PlannedItem(location, entry.name, safe_name, max(entry.size, 0), into), ()
        if entry.kind == "folder":
            listing = self._source.list_folder(location, self._token)
            if listing.notice:
                self._add_problem(location, _PARTLY_COPIED_MESSAGE)
            creates = _TargetFolder()
            return _PlannedItem(location, entry.name, safe_name, 0, into, creates), listing.entries
        if entry.kind == "link":
            raise ItemRefused(_LINK_MESSAGE)
        if entry.kind == "unreadable":
            raise ItemRefused(_UNREADABLE_MESSAGE)
        raise ItemRefused(_SPECIAL_MESSAGE)

    def _create_folder(self, item: _PlannedItem, folder: Path, creates: _TargetFolder) -> None:
        creates.path = _claim(folder / item.safe_name, item.into.taken, Path.mkdir)
        self._count_renamed(item, creates.path)

    def _copy_file(self, item: _PlannedItem, folder: Path) -> None:
        part = folder / f"zlog-{secrets.token_hex(8)}.part"
        written = 0

        def add(count: int) -> None:
            nonlocal written
            written = min(written + count, item.size)
            self._report(written)

        try:
            self._source.copy_file(item.location, part, add, self._token)
            saved = _claim(folder / item.safe_name, item.into.taken, part.rename)
        finally:
            with suppress(OSError):
                part.unlink(missing_ok=True)
        self.saved.append(saved)
        self._count_renamed(item, saved)

    def _count_renamed(self, item: _PlannedItem, made: Path) -> None:
        self._renamed += made.name != item.name

    def _add_problem(self, location: DeviceLocation, reason: str) -> None:
        self._token.raise_if_cancelled()
        self._problems.append(f"{printable(self._source.display_path(location))}: {reason}")

    def _report(self, extra: int) -> None:
        self._on_progress(
            CopyProgress(
                counting=False,
                files_found=self._files,
                files_done=len(self.saved),
                bytes_done=self._bytes_done + extra,
                bytes_total=self._bytes_total,
            )
        )


def _claim(target: Path, taken: set[str], create: Callable[[Path], object]) -> Path:
    while True:
        free = free_target(target, taken)
        taken.add(free.name.casefold())
        try:
            create(free)
        except FileExistsError:
            continue
        return free


def _pc_failure(item: _PlannedItem, exc: OSError) -> str:
    reason = exc.strerror or str(exc)
    if item.creates is None:
        return f"This PC could not save the file: {reason}"
    return f"This PC could not create the folder, so nothing in it was copied: {reason}"


def _is_disk_full(exc: OSError) -> bool:
    return exc.errno in _DISK_FULL_ERRNOS or getattr(exc, "winerror", 0) in _DISK_FULL_WINERRORS


def _is_control(char: str) -> bool:
    return unicodedata.category(char) in ("Cc", "Zl", "Zp")


def _fitted(name: str, mark: str = "") -> str:
    suffix = Path(name).suffix
    if len(suffix) > _MAX_SUFFIX:
        suffix = ""
    stem = name.removesuffix(suffix)
    while _name_length(stem + mark + suffix) > _MAX_NAME:
        stem = stem[:-1]
    return stem + mark + suffix


def _name_length(name: str) -> int:
    return len(name.encode("utf-16-le", "surrogatepass")) // 2
