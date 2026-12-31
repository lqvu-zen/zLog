"""Background download of platform-tools and go-ios (see docs/plans/bundle-adb.md).

Same signal discipline as every other reader (AdbReader, DebugOutputReader):
runs entirely off the main thread and reaches the UI only via signals. The
integrity check (verify_download) is the load-bearing step — we're fetching an
executable and running it, so a failed/tampered download must never install.
"""

from __future__ import annotations

import io
import os
import queue
import shutil
import threading
import time
import uuid
import zipfile
from collections.abc import Callable
from contextlib import suppress
from functools import partial
from pathlib import Path
from urllib.request import Request, urlopen

from PySide6.QtCore import QThread, Signal

from zlog.core.adbfetch import verify_download
from zlog.core.adbpath import managed_adb_path
from zlog.core.applog import get_logger

_log = get_logger()

_CHUNK = 65536
_POLL_SECONDS = 0.05
_UNPACK_GRACE_SECONDS = 2.0


def _safe_extract(zf: zipfile.ZipFile, dest_dir: Path) -> None:
    """Extract, refusing any entry that would land outside `dest_dir`. Belt
    and suspenders: the archive is already hash-verified against a pinned
    known-good build, but a zip's path entries are still untrusted input."""
    dest_root = dest_dir.resolve()
    for member in zf.namelist():
        target = (dest_root / member).resolve()
        if target != dest_root and dest_root not in target.parents:
            raise ValueError(f"Unsafe path in archive: {member!r}")
    zf.extractall(dest_root)


def _fetch(url: str, name: str, stop: threading.Event, report: Callable[[int, int], None]) -> bytes:
    req = Request(url, headers={"User-Agent": f"zlog-{name}-fetch"})
    chunks: list[bytes] = []
    read = 0
    with urlopen(req, timeout=30) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        while not stop.is_set():
            chunk = resp.read(_CHUNK)
            if not chunk:
                break
            chunks.append(chunk)
            read += len(chunk)
            report(read, total)
    return b"" if stop.is_set() else b"".join(chunks)


def _unpack(data: bytes, folder: Path, program: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        _safe_extract(zf, folder)
    if not program.is_file():
        raise FileNotFoundError(f"{program.name} is not in the archive")


def _install_program(
    data: bytes, folder: Path, program: Path, stop: threading.Event, _report
) -> None:
    staging = folder.with_name(f"{folder.name}-{uuid.uuid4().hex}.partial")
    staging.mkdir(parents=True)
    try:
        _unpack(data, staging, staging / program.name)
        if stop.is_set():
            raise InterruptedError("cancelled")
        folder.mkdir(exist_ok=True)
        os.replace(staging / program.name, program)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def run_detached(
    work: Callable[[threading.Event, Callable[..., None]], object],
    stop: threading.Event,
    on_report: Callable[..., None] | None = None,
    grace: float = 0.0,
):
    messages: queue.SimpleQueue = queue.SimpleQueue()

    def run() -> None:
        try:
            result = work(stop, lambda *values: messages.put(("report", values)))
        except Exception as exc:
            messages.put(("error", exc))
        else:
            messages.put(("result", result))

    threading.Thread(target=run, daemon=True).start()
    give_up_at = None
    while True:
        if stop.is_set() and give_up_at is None:
            give_up_at = time.monotonic() + grace
        try:
            kind, value = messages.get(timeout=_POLL_SECONDS)
        except queue.Empty:
            if give_up_at is not None and time.monotonic() >= give_up_at:
                raise InterruptedError("cancelled") from None
            continue
        if kind == "result":
            return value
        if kind == "error":
            raise value
        if on_report is not None:
            on_report(*value)


class ToolFetcher(QThread):
    progress = Signal(int, int)  # bytes read, total bytes (0 if unknown)
    done = Signal(str)
    error = Signal(str)

    def __init__(
        self,
        url: str,
        expected_sha256: str,
        dest_dir: str,
        name: str,
        program_path: str,
        parent=None,
    ):
        super().__init__(parent)
        self.url = url
        self.expected_sha256 = expected_sha256
        self.dest_dir = dest_dir
        self.name = name
        self.program_path = program_path
        self._stop = threading.Event()

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def cancel(self) -> None:
        """Best-effort: returns at once, before the thread has ended."""
        self._stop.set()

    def run(self) -> None:
        try:
            data = self._download()
        except Exception as exc:
            if not self.cancelled:
                _log.exception("%s download failed", self.name)
                self.error.emit(f"Download failed: {exc}")
            return
        if self.cancelled:
            return
        if not verify_download(data, self.expected_sha256):
            _log.error("%s download failed verification (%d bytes)", self.name, len(data))
            self.error.emit("Downloaded file failed verification — nothing was installed.")
            return
        try:
            self._install(data)
        except Exception as exc:
            if not self.cancelled:
                _log.exception("Could not install fetched %s", self.name)
                self.error.emit(f"Could not install {self.name}: {exc}")
            return
        _log.info("%s fetched and installed: %s", self.name, self.program_path)
        self.done.emit(self.program_path)

    def _download(self) -> bytes:
        return run_detached(partial(_fetch, self.url, self.name), self._stop, self.progress.emit)

    def _install(self, data: bytes) -> None:
        run_detached(
            partial(_install_program, data, Path(self.dest_dir), Path(self.program_path)),
            self._stop,
            grace=_UNPACK_GRACE_SECONDS,
        )


class AdbFetcher(ToolFetcher):
    def __init__(self, url: str, expected_sha256: str, dest_dir: str, parent=None):
        super().__init__(url, expected_sha256, dest_dir, "adb", managed_adb_path(dest_dir), parent)

    def _download(self) -> bytes:
        return _fetch(self.url, self.name, self._stop, self.progress.emit)

    def _install(self, data: bytes) -> None:
        program = Path(self.program_path)
        was_there = program.exists()
        try:
            _unpack(data, Path(self.dest_dir), program)
            if self.cancelled:
                raise InterruptedError("cancelled")
        except Exception:
            if not was_there:
                with suppress(OSError):
                    program.unlink()
            raise
