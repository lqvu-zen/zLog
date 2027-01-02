from __future__ import annotations

import contextlib
import queue
import subprocess
import threading
import time
from collections import deque
from typing import IO

from PySide6.QtCore import QThread, Signal

from zlog.core.applog import get_logger
from zlog.core.ioslog import parse_ios_line, split_rows
from zlog.core.models import LogEntry
from zlog.ios import tool

_log = get_logger()

_BATCH_SIZE = 2000
_FLUSH_INTERVAL = 0.1
_END_TIMEOUT = 2.0
_END_POLL = 0.02
_STDERR_LINES = 50


class IosLogReader(QThread):
    batch_ready = Signal(list)
    error = Signal(str)
    stream_ended = Signal()
    process_names = Signal(dict)

    def __init__(self, serial: str, tool_dir: str, parent=None):
        super().__init__(parent)
        self.serial = serial
        self.tool_dir = tool_dir
        self._running = True
        self._lines: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._batch: list[LogEntry] = []
        self._names: dict[str, str] = {}
        self._new_names: dict[str, str] = {}
        self._last_flush = 0.0

    def run(self) -> None:
        if not self._running:
            return
        try:
            process = tool.start(tool.log_command(self.tool_dir, self.serial))
        except FileNotFoundError:
            _log.error("go-ios not found in %r", self.tool_dir)
            place = f" in '{self.tool_dir}'" if self.tool_dir else ""
            self.error.emit(f"Could not find go-ios{place}. Use File → Set up iPhone… to get it.")
            return
        except (OSError, ValueError) as exc:
            _log.error("go-ios did not start: %s", exc)
            self.error.emit(f"Could not start go-ios: {exc}")
            return
        _log.info("iPhone log started")
        try:
            self._stream(process)
        except Exception as exc:
            _log.exception("iPhone log reading stopped")
            self._flush()
            self.error.emit(f"iPhone log reading stopped: {exc}")
        finally:
            _end_process(process)

    def stop(self) -> None:
        self._running = False
        self._lines.put(None)
        self.wait()

    def _stream(self, process: subprocess.Popen[str]) -> None:
        errors: deque[str] = deque(maxlen=_STDERR_LINES)
        threading.Thread(
            target=_read_lines, args=(process.stdout, self._lines), daemon=True
        ).start()
        drain = threading.Thread(target=_drain, args=(process.stderr, errors), daemon=True)
        drain.start()
        self._last_flush = time.monotonic()
        while self._running:
            try:
                line = self._lines.get(timeout=_FLUSH_INTERVAL)
            except queue.Empty:
                self._flush()
                continue
            if line is None:
                break
            self._add(line.rstrip("\n"))
            waited = time.monotonic() - self._last_flush
            if len(self._batch) >= _BATCH_SIZE or waited >= _FLUSH_INTERVAL:
                self._flush()
        self._flush()
        if self._running:
            self._report_end(process, drain, errors)

    def _add(self, line: str) -> None:
        entry, name = parse_ios_line(line)
        if name and self._names.get(entry.pid) != name:
            self._names[entry.pid] = name
            self._new_names[entry.pid] = name
        self._batch.extend(split_rows(entry))

    def _flush(self) -> None:
        self._last_flush = time.monotonic()
        names, self._new_names = self._new_names, {}
        batch, self._batch = self._batch, []
        if names:
            self.process_names.emit(names)
        if batch:
            self.batch_ready.emit(batch)

    def _report_end(
        self, process: subprocess.Popen[str], drain: threading.Thread, errors: deque[str]
    ) -> None:
        deadline = time.monotonic() + _END_TIMEOUT
        while process.poll() is None or drain.is_alive():
            if not self._running or time.monotonic() >= deadline:
                break
            time.sleep(_END_POLL)
        if not self._running:
            return
        lines = list(errors)
        failure = tool.read_failure(lines)
        if failure and not failure.dropped:
            _log.error("go-ios failed: %s", failure.message)
            self.error.emit(failure.message)
        elif failure or process.returncode == 0:
            self.stream_ended.emit()
        else:
            _log.error("go-ios ended with %s: %s", process.returncode, "".join(lines))
            self.error.emit(
                "go-ios closed its log but did not exit."
                if process.returncode is None
                else f"go-ios stopped with exit code {process.returncode}."
            )


def _read_lines(pipe: IO[str], lines: queue.SimpleQueue[str | None]) -> None:
    try:
        with pipe:
            for line in pipe:
                lines.put(line)
    finally:
        lines.put(None)


def _drain(pipe: IO[str], errors: deque[str]) -> None:
    with pipe:
        errors.extend(pipe)


def _end_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(_END_TIMEOUT)
