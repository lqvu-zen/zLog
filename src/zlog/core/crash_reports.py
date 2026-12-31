from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from zlog.core.parser import parse_line
from zlog.core.symbolicate import Symbolicator

_ILLEGAL_NAME_CHARS = frozenset('<>:"/\\|?*')
_MAX_APP_IN_NAME = 80
_MAX_TIME_IN_NAME = 40


@dataclass(frozen=True, slots=True)
class CrashReport:
    id: str
    time: str
    app: str
    kind: str
    reason: str
    text: str | None = None
    abi: str = ""


@dataclass(frozen=True, slots=True)
class CrashReportList:
    reports: tuple[CrashReport, ...] = ()
    notice: str = ""


class CrashReportError(Exception):
    pass


class CrashReportSource(Protocol):
    device_label: str
    empty_message: str

    def list_reports(self) -> CrashReportList: ...

    def read_report(self, report: CrashReport) -> str: ...

    def cancel(self) -> None: ...


class ReportSymbols:
    def __init__(self, shared: Symbolicator):
        self._shared = shared
        self._caches: dict[str, dict[tuple[str, str], str | None]] = {}

    def native_cache(self, abi: str) -> dict[tuple[str, str], str | None]:
        return self._caches.setdefault(abi, {})

    def for_abi(self, abi: str) -> Symbolicator:
        symbolicator = Symbolicator()
        symbolicator.mapping = self._shared.mapping
        symbolicator.enabled = self._shared.enabled
        symbolicator.native_cache = self.native_cache(abi)
        return symbolicator


def filter_reports(reports: Iterable[CrashReport], needle: str) -> list[CrashReport]:
    wanted = needle.strip().casefold()
    return [
        report
        for report in reports
        if not wanted
        or not report.app
        or wanted in report.app.casefold()
        or wanted in report.reason.casefold()
    ]


def symbolicate_report(text: str, symbolicator: Symbolicator) -> str:
    return "\n".join(_symbolicate_line(line, symbolicator) for line in text.split("\n"))


def _symbolicate_line(line: str, symbolicator: Symbolicator) -> str:
    entry = parse_line(line)
    if not entry.level or not entry.message:
        return symbolicator.apply(line)
    prefix = line[: len(line) - len(entry.message)]
    return prefix + symbolicator.apply(entry.message)


def report_file_name(report: CrashReport) -> str:
    parts = [
        _safe_name_part(report.app, _MAX_APP_IN_NAME),
        _safe_name_part(report.time, _MAX_TIME_IN_NAME),
    ]
    named = [part for part in parts if part] or ["report"]
    return "-".join(["crash", *named]) + ".txt"


def _safe_name_part(value: str, limit: int) -> str:
    cleaned = "".join(
        char
        if char.isprintable() and not char.isspace() and char not in _ILLEGAL_NAME_CHARS
        else "-"
        for char in value
    )
    return cleaned[:limit].strip("-. ")
