"""Load/save user settings as JSON — pure, no Qt, so it's unit-testable.

The UI decides *where* the file lives (an OS config dir) and how to apply the
values to widgets; this module only serializes a plain dict and is tolerant of a
missing or corrupt file (falling back to defaults).
"""

from __future__ import annotations

import copy
import json
import os

DEFAULTS: dict = {
    "geometry": "",  # base64 of QWidget.saveGeometry(), opaque to core
    "theme": "Light",
    "custom_themes": [],  # user-saved Theme dicts (see core/theme_io.py); loads before "theme"
    "follow": True,
    "min_level": "V",
    "regex": False,
    "case": False,  # case-sensitive search
    "tag_highlights": {},  # tag -> hex color
    "highlight_rules": [],  # persistent {pattern, regex, color} rules (see core/highlight_rules.py)
    "redact_on_export": False,  # mask emails/IPs/tokens when saving/exporting (see core/redact.py)
    "fold_traces": False,  # collapse Java stack-trace frames under their header (see core/trace.py)
    "show_details": True,
    "hidden_columns": [],
    "clear_on_start": False,
    "last_device": "",  # serial of the last-selected device, reselected on launch
    "filter_presets": [],  # named filter combos (see core/presets.py)
    "search_mode": "filter",  # "filter" hides non-matches; "highlight" tints matches
    "time_mode": "absolute",  # Time column: "absolute" | "since_start" | "delta"
    "font_delta": 0,  # point-size offset applied to the table + detail pane
    "font_family": "",  # chosen log font family ("" = built-in monospace chain)
    "density": "default",  # row-padding preset: compact | default | comfortable
    "search_history": [],  # recent query-bar entries (see core/history.py)
    "log_buffers": [],  # adb logcat -b buffers ([] = adb default)
    "tail_count": 10000,  # start from the last N lines (0 = whole buffer)
    "max_rows": 100_000,  # ring-buffer cap on retained lines (0 = unlimited)
    "recent_files": [],  # recently opened/saved .log paths (see core/history.py)
    "tabs": [],  # open tabs to restore on launch (see core/tabstate.py)
    "reopen_last": False,  # reopen the most-recent log on launch
    "autosave": False,  # stream capture to disk while running (see core/autosave.py)
    "saved_filters_open": None,
    "splitter_state": "",  # base64 QSplitter.saveState() for the log/detail divider
    "collapse": False,  # hide consecutive duplicate lines
    "watch": "",  # substring; notify when a captured line matches
    "watch_command": "",  # optional argv template run (no shell) on a watch hit
    "watch_webhook": "",  # optional URL POSTed to (JSON) on a watch hit
    "extract_patterns": [],  # user regex named-group field extractors (see core.extract)
    "json_autodetect": False,  # auto-detect an embedded JSON object as extra fields
    "show_process": False,  # show the resolved process/package-name column
    "wrap": True,  # wrap long messages across as many lines as needed
    "show_histogram": False,  # show the timeline volume/error band above the log
    "show_sticky_header": False,  # pin the anchor (selected/bookmark) row while scrolling
    "line_numbers": False,  # show a left gutter of source-row line numbers
    "adb_path": "",  # explicit adb executable path ("" = use "adb" from PATH)
    "ios_tool_dir": "",
    "adb_setup_asked": False,  # the fetch-adb prompt has been offered once (see bundle-adb.md)
    "last_launch": {"exe": "", "args": "", "cwd": ""},  # prefills Launch App… next time
    "log_formats": [],  # user-defined LogFormat dicts (see core/logformat.py); builtins are code
    "mapping_path": "",  # ProGuard/R8 mapping.txt for Java/Kotlin deobfuscation
    "symbols_dir": "",  # directory of unstripped .so files for native symbolication
    "addr2line_path": "",  # addr2line/llvm-addr2line executable ("" = "addr2line" from PATH)
    "symbolicate_enabled": True,  # the Symbol bar's on/off toggle
    "last_network_port": 0,  # prefills Listen on Network… next time (0 = choose a port)
}


def load_settings(path: str) -> dict:
    """Return settings merged over defaults; unknown/missing keys are ignored.

    A missing file (OSError) or corrupt JSON (ValueError) both fall back to
    defaults. Split into two `except` clauses on purpose — the installed ruff
    formatter mangles a parenthesized `except (OSError, ValueError)` tuple.
    """
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as fh:
            stored = json.load(fh)
    except OSError:
        return data
    except ValueError:
        return data
    if isinstance(stored, dict):
        for key in DEFAULTS:
            if key in stored:
                data[key] = stored[key]
    return data


def save_settings(path: str, data: dict) -> None:
    """Write the known settings keys to `path` as JSON (creates parent dirs)."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    payload = {key: data[key] for key in DEFAULTS if key in data}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
