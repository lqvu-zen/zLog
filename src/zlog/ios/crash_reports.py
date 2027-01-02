from __future__ import annotations

import os
import tempfile
import threading
from pathlib import PureWindowsPath

from zlog.core.applog import get_logger
from zlog.core.crash_reports import CrashReport, CrashReportError, CrashReportList
from zlog.core.ips_report import has_json_body, is_listed, parse_ips, report_type
from zlog.ios.tool import UntrustedPhone, copy_crash_reports, list_crash_reports

_log = get_logger()

_FOLDER_PREFIX = "zlog-crash-"
_HEADER_LIMIT = 64 * 1024
_NOTHING_COPIED = "go-ios copied nothing"

_UNTRUSTED_MESSAGE = (
    "This iPhone doesn't trust this PC yet. Unlock it, tap Trust, then press Refresh."
)
_TOOL_MISSING_MESSAGE = "Could not find go-ios. Use File → Set up iPhone… to get it."
_SLOW_MESSAGE = "The iPhone took too long to answer. Check the cable, then press Refresh."
_UNSAFE_MESSAGE = "The iPhone listed a report name that zLog won't copy, so nothing was copied."
_CANCELLED_MESSAGE = "Reading the crash reports was cancelled."
_PARTIAL_NOTICE = "Some reports could not be copied. Press Refresh to try again."
_ONLY_OTHERS_NOTICE = "No crash reports on this iPhone."


class IosCrashReportSource:
    empty_message = "No crash reports saved on this iPhone."

    def __init__(self, serial: str, name: str, tool_dir: str):
        self.device_label = name
        self._serial = serial
        self._tool_dir = tool_dir
        self._stop = threading.Event()

    def list_reports(self) -> CrashReportList:
        try:
            names = list_crash_reports(self._tool_dir, self._serial, self._stop)
        except (RuntimeError, OSError) as exc:
            raise _explained(exc) from exc
        if not names:
            return CrashReportList()
        if any(_is_unsafe(name) for name in names):
            _log.error("An iPhone listed a crash report name outside its folder")
            raise CrashReportError(_UNSAFE_MESSAGE)
        try:
            with tempfile.TemporaryDirectory(
                prefix=_FOLDER_PREFIX, ignore_cleanup_errors=True
            ) as folder:
                return self._copy_and_read(folder)
        except OSError as exc:
            raise CrashReportError(
                f"The reports could not be copied to this PC: {exc.strerror or exc}."
            ) from exc

    def read_report(self, report: CrashReport) -> str:
        return report.text or ""

    def cancel(self) -> None:
        self._stop.set()

    def _copy_and_read(self, folder: str) -> CrashReportList:
        failure = self._copy(folder)
        reports, others = _read_folder(folder, complete=failure is None)
        if not reports and not others:
            raise _explained(failure or RuntimeError(_NOTHING_COPIED))
        notices = []
        if failure:
            _log.warning("Copying crash reports from an iPhone stopped early: %s", failure)
            notices.append(_PARTIAL_NOTICE)
        elif not reports:
            notices.append(_ONLY_OTHERS_NOTICE)
        if others:
            notices.append(_others_notice(others))
        reports.sort(key=lambda report: (report.time, report.id), reverse=True)
        return CrashReportList(tuple(reports), " ".join(notices))

    def _copy(self, folder: str) -> Exception | None:
        try:
            copy_crash_reports(self._tool_dir, self._serial, folder, self._stop)
        except InterruptedError as exc:
            raise _explained(exc) from exc
        except (RuntimeError, OSError) as exc:
            return exc
        return None


def _read_folder(folder: str, complete: bool) -> tuple[list[CrashReport], int]:
    reports = []
    others = 0
    with os.scandir(folder) as entries:
        files = [entry for entry in entries if entry.is_file(follow_symlinks=False)]
    for file in files:
        text = None if _is_analytics(file.name) else _read_listed(file.path)
        if text is None:
            others += 1
        elif complete or has_json_body(text):
            reports.append(parse_ips(file.name, text))
    return reports, others


def _read_listed(path: str) -> str | None:
    with open(path, "rb") as file:
        first_line = file.readline(_HEADER_LIMIT)
        if not is_listed(report_type(first_line.decode("utf-8", "replace"))):
            return None
        return (first_line + file.read()).decode("utf-8", "replace")


def _is_analytics(file_name: str) -> bool:
    return file_name.rpartition(".ips")[2].startswith(".ca")


def _is_unsafe(name: str) -> bool:
    return any(
        part in ("", ".", "..") or "\\" in part or bool(PureWindowsPath(part).drive)
        for part in name.split("/")
    )


def _explained(exc: Exception) -> CrashReportError:
    if isinstance(exc, UntrustedPhone):
        return CrashReportError(_UNTRUSTED_MESSAGE)
    if isinstance(exc, FileNotFoundError):
        return CrashReportError(_TOOL_MISSING_MESSAGE)
    if isinstance(exc, TimeoutError):
        return CrashReportError(_SLOW_MESSAGE)
    if isinstance(exc, InterruptedError):
        return CrashReportError(_CANCELLED_MESSAGE)
    problem = str(exc)
    if not problem.endswith((".", "?", "!")):
        problem += "."
    return CrashReportError(
        f"The iPhone's crash reports could not be read: {problem} "
        "Check the cable, then press Refresh."
    )


def _others_notice(count: int) -> str:
    if count == 1:
        return "1 report of another type is not listed."
    return f"{count} reports of other types are not listed."
