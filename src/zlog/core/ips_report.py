from __future__ import annotations

import json
import re

from zlog.core.crash_reports import CrashReport

_CRASH_TYPES = ("309", "109")
_MAX_FRAMES = 30
_SECONDS = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d")
_NAME_TIME = re.compile(r"-(\d{4}-\d\d-\d\d)-(\d\d)(\d\d)(\d\d)")
_LABEL_WIDTH = 10


def report_type(first_line: str) -> str | None:
    bug_type = _read_object(first_line).get("bug_type")
    return bug_type if isinstance(bug_type, str) else None


def is_listed(bug_type: str | None) -> bool:
    return bug_type is None or bug_type in _CRASH_TYPES


def has_json_body(text: str) -> bool:
    return bool(_read_object(text.partition("\n")[2]))


def parse_ips(file_name: str, text: str) -> CrashReport:
    first_line, _newline, rest = text.partition("\n")
    header, body = _read_object(first_line), _read_object(rest)
    facts = _facts(header, body)
    return CrashReport(
        id=file_name,
        time=_time(header, file_name),
        app=_string(header, "app_name") or _string(header, "name") or _app_in_name(file_name),
        kind="Crash" if report_type(first_line) in _CRASH_TYPES else "Unknown",
        reason=_reason(body),
        text=f"{facts}\n\nFull report:\n{text}" if facts else text,
    )


def _read_object(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError, RecursionError:
        return {}
    return data if isinstance(data, dict) else {}


def _string(data: dict, key: str) -> str:
    return _one_line(data.get(key))


def _one_line(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.encode("utf-8", "replace").decode("utf-8").split())


def _object(data: dict, key: str) -> dict:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def _list(data: dict, key: str) -> list:
    value = data.get(key)
    return value if isinstance(value, list) else []


def _number(data: dict, key: str) -> int | None:
    value = data.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _time(header: dict, file_name: str) -> str:
    stamp = _SECONDS.match(_string(header, "timestamp"))
    if stamp:
        return stamp.group()
    found = _NAME_TIME.search(file_name)
    return "{} {}:{}:{}".format(*found.groups()) if found else ""


def _app_in_name(file_name: str) -> str:
    found = _NAME_TIME.search(file_name)
    return file_name[: found.start()] if found else file_name.partition(".ips")[0]


def _reason(body: dict) -> str:
    exception, termination = _object(body, "exception"), _object(body, "termination")
    signal = _string(exception, "signal")
    namespace, code = _string(termination, "namespace"), _number(termination, "code")
    parts = [
        _string(exception, "type") + (f" ({signal})" if signal else ""),
        f"{namespace} {code:#x}" if namespace and code is not None else namespace,
    ]
    return ", ".join(part.strip() for part in parts if part)


def _messages(body: dict) -> list[str]:
    found = list(_list(_object(body, "termination"), "reasons"))
    for texts in _object(body, "asi").values():
        found += texts if isinstance(texts, list) else []
    return [message for message in map(_one_line, found) if message]


def _facts(header: dict, body: dict) -> str:
    phone = (_string(body, "modelCode"), _string(header, "os_version"))
    rows = [
        ("App", _with_detail(_string(header, "app_name"), _string(header, "bundleID"))),
        ("Version", _with_detail(_string(header, "app_version"), _string(header, "build_version"))),
        ("Time", _string(header, "timestamp")),
        ("iPhone", ", ".join(part for part in phone if part)),
        ("Reason", _reason(body)),
        ("Message", ("\n" + " " * _LABEL_WIDTH).join(_messages(body))),
    ]
    lines = [f"{label + ':':<{_LABEL_WIDTH}}{value}" for label, value in rows if value]
    images = _list(body, "usedImages")
    sections = ["\n".join(lines), _crashed_thread(body, images)]
    backtrace = _list(body, "lastExceptionBacktrace")
    if backtrace:
        sections.append("\n".join(["Exception backtrace:", *_frames(backtrace, images)]))
    return "\n\n".join(section for section in sections if section)


def _with_detail(value: str, detail: str) -> str:
    return f"{value} ({detail})" if value and detail else value or detail


def _crashed_thread(body: dict, images: list) -> str:
    threads = _list(body, "threads")
    index = _number(body, "faultingThread")
    if index is None or not 0 <= index < len(threads) or not isinstance(threads[index], dict):
        return ""
    thread = threads[index]
    frames = _frames(_list(thread, "frames"), images)
    if not frames:
        return ""
    name = _string(thread, "queue") or _string(thread, "name")
    return "\n".join([f"{_with_detail(f'Crashed thread {index}', name)}:", *frames])


def _frames(frames: list, images: list) -> list[str]:
    lines = [
        f"{number:<3}{_frame(frame if isinstance(frame, dict) else {}, images)}"
        for number, frame in enumerate(frames[:_MAX_FRAMES])
    ]
    if len(frames) > _MAX_FRAMES:
        lines.append(f"… {len(frames) - _MAX_FRAMES} more in the full report")
    return lines


def _frame(frame: dict, images: list) -> str:
    index = _number(frame, "imageIndex")
    known = index is not None and 0 <= index < len(images) and isinstance(images[index], dict)
    image = (_string(images[index], "name") if known else "") or "?"
    symbol = _string(frame, "symbol")
    offset = _number(frame, "symbolLocation" if symbol else "imageOffset")
    place = f"{image}  {symbol}" if symbol else image
    return place if offset is None else f"{place} + {offset}"
