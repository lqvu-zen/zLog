from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, tzinfo

from zlog.core.models import LogEntry

_LEVELS = {
    "Debug": "D",
    "Info": "I",
    "Notice": "I",
    "Default": "I",
    "Warning": "W",
    "Error": "E",
    "Fault": "F",
    "Critical": "F",
    "Alert": "F",
    "Emergency": "F",
}


def parse_ios_line(line: str, zone: tzinfo | None = None) -> tuple[LogEntry, str]:
    unparsed = LogEntry(time="", pid="", tid="", level="", tag="", message=line), ""
    try:
        data = json.loads(line)
    except ValueError, RecursionError:
        return unparsed
    if not isinstance(data, dict):
        return unparsed
    pid, timestamp, message = data.get("pid"), data.get("timestamp"), data.get("message")
    if type(pid) is not int or not isinstance(timestamp, str) or not isinstance(message, str):
        return unparsed
    try:
        time = _row_time(timestamp, zone)
    except ValueError, OverflowError, OSError:
        return unparsed
    process = _process_name(data)
    thread = data.get("threadId")
    entry = LogEntry(
        time=time,
        pid=str(pid),
        tid=str(thread) if type(thread) is int else "0",
        level=_LEVELS.get(str(data.get("levelName")), "I"),
        tag=_clean_tag(_subsystem(data) or process),
        message=message,
    )
    return entry, process


def split_rows(entry: LogEntry) -> list[LogEntry]:
    if not entry.level:
        return [entry]
    lines = entry.message.splitlines() or [""]
    return [dataclasses.replace(entry, message=line) for line in lines]


def _row_time(timestamp: str, zone: tzinfo | None) -> str:
    when = datetime.fromisoformat(timestamp)
    if when.utcoffset() == timedelta(0):
        when = when.astimezone(zone)
    return f"{when:%m-%d %H:%M:%S}.{when.microsecond // 1000:03d}"


def _process_name(data: dict) -> str:
    filename = data.get("filename")
    return filename.rsplit("/", 1)[-1] if isinstance(filename, str) else ""


def _subsystem(data: dict) -> str:
    label = data.get("label")
    subsystem = label.get("subsystem") if isinstance(label, dict) else None
    return subsystem if isinstance(subsystem, str) else ""


def _clean_tag(tag: str) -> str:
    return " ".join(tag.replace(":", "_").split())
