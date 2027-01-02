"""Headless-capable launch + screenshot driver for zLog.

Renders the running window to a PNG with ``QWidget.grab()``, which paints the
widget tree to a pixmap. That works under Qt's ``offscreen`` platform, so it needs
no physical display — handy for CI and for agents verifying a UI change.

Usage:
    uv run --with pillow python .claude/skills/run-zlog/scripts/driver.py [scenario]

Scenarios:
    smoke      (default) idle, empty window
    populated  table seeded with sample log lines
    filtered   seeded, then min-level set to Warning
    devices    device picker populated with fake devices
    package-filter  rows narrowed to a single PID (as the package filter does)
    regex-search    rows matched by a regular expression
    opened          a log loaded from saved threadtime text
    dark            the Dark theme applied to a populated table
    first-run       a fresh profile, then the Saved Filters dock empty and filled
    no-adb          adb missing: idle, capturing and disconnected
    dark-fields     fields in every theme, at rest, focused and invalid
    iphone-streaming  an iPhone: looked for, untrusted, listing failed, without adb,
                    streaming in Light and Dark, disconnected, with a long name
    header-idle     the header with a device and with none, Light and Dark
    header-streaming  the header streaming, paused and with Follow off
    symbols-popup   the Symbols popup, empty and loaded, and the button's dot
    device-files    the Device Files window in every state
    ios-setup-*     the Set up iPhone dialog: missing, ready, checking, downloading,
                    cancelling, cancelled, error, installed, bad-folder

Screenshots are written to ``../screenshots/`` next to this script.

The driver talks to the live app objects directly (``window.model``,
``window.proxy``, ``window.search``, ``window._populate_devices``), so it can reach
UI states without a device or a running ``adb``. To add a state, copy a
``scenario_*`` function, drive the widgets, call ``_shot(...)``, and register it in
``SCENARIOS``.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from functools import partial
from pathlib import Path

# Fall back to the offscreen platform when there's no display (e.g. CI, agents).
# On Windows there's no DISPLAY/WAYLAND_DISPLAY to check, but the native "windows"
# platform doesn't reliably flush a fresh selection repaint to an invisible/
# off-screen window before grab() — it can bake a stale, illegible row into the
# pixmap no matter how long we wait. offscreen's backing store grabs correctly,
# but needs QT_QPA_FONTDIR pointed at a real font directory or it renders no text.
if sys.platform.startswith("win"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
elif (
    sys.platform.startswith("linux")
    and not os.environ.get("DISPLAY")
    and not os.environ.get("WAYLAND_DISPLAY")
):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Some scenarios print sample data containing non-ASCII glyphs (e.g. the "●"
# running-process marker) for debugging; Windows' console codepage (cp1252)
# can't encode those and would crash the print before a screenshot is ever
# taken. Reconfigure stdout/stderr to tolerate it everywhere in this script.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")

from PySide6.QtCore import QItemSelectionModel, QObject, Signal  # noqa: E402  (after env setup)
from PySide6.QtWidgets import QApplication  # noqa: E402

from zlog.core.devices import Device  # noqa: E402
from zlog.core.models import LogEntry  # noqa: E402
from zlog.ui.main_window import MainWindow  # noqa: E402

SHOTS = Path(__file__).resolve().parent.parent / "screenshots"

# A small, representative slice of logcat output covering several levels and an
# unparsed banner line, so screenshots show realistic content and row coloring.
SAMPLE = [
    LogEntry(
        "06-30 12:34:56.001",
        "1287",
        "1287",
        "I",
        "ActivityManager",
        "Start proc com.example.app for activity",
    ),
    LogEntry(
        "06-30 12:34:56.042",
        "1287",
        "1300",
        "D",
        "ViewRootImpl",
        "Relayout returned: old=[0,0][0,0]",
    ),
    LogEntry(
        "06-30 12:34:56.110",
        "1287",
        "1287",
        "W",
        "Choreographer",
        "Skipped 12 frames! The app may be doing too much work on its main thread.",
    ),
    LogEntry("06-30 12:34:56.220", "1287", "1342", "E", "AndroidRuntime", "FATAL EXCEPTION: main"),
    LogEntry(
        "06-30 12:34:56.221",
        "1287",
        "1342",
        "F",
        "AndroidRuntime",
        "Process com.example.app crashed",
    ),
    LogEntry("06-30 12:34:56.400", "980", "980", "I", "WifiService", 'Connected to network "home"'),
    LogEntry("", "", "", "", "", "--------- beginning of crash"),
]

FAKE_DEVICES = [
    Device("emulator-5554", "device"),
    Device("0A2B1C3D4E5F", "device"),
    Device("FFEE9988", "unauthorized"),
]


def _shot(window: MainWindow, name: str) -> None:
    # Let repaints fully settle before grabbing. Under the offscreen QPA platform,
    # the backing store's update-compression uses a real timer, so a tight
    # processEvents() loop with no elapsed wall-clock time can still grab a
    # mid-repaint (visually broken) frame after a selectRow()/scrollTo(). A short
    # sleep between spins gives that timer a chance to actually fire.
    # A whole-app QApplication.setStyleSheet() swap (theme changes) needs more
    # settle time than a single-widget repaint for its style repolish to reach
    # every top-level chrome widget under the offscreen platform — 10 iterations
    # was marginal and could grab menu bar/toolbar rows still in their old
    # colors while the table below (which gets an explicit .update() call) had
    # already repainted. 25 is comfortably past where that was observed to settle.
    for _ in range(25):
        QApplication.processEvents()
        time.sleep(0.02)
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / f"{name}.png"
    window.grab().save(str(path))
    print(f"wrote {path}")


def _seed(window: MainWindow, repeat: int = 1) -> None:
    window.model.append_entries(SAMPLE * repeat)


def scenario_smoke(window: MainWindow) -> None:
    _shot(window, "smoke-idle")


def scenario_populated(window: MainWindow) -> None:
    _seed(window, 30)
    _shot(window, "populated")


def scenario_filtered(window: MainWindow) -> None:
    _seed(window, 30)
    window.proxy.set_min_level("W")
    _shot(window, "filtered-warn-and-above")


def scenario_auto_hide_columns(window: MainWindow) -> None:
    # DBWIN/Launch-App-style rows: no tid, no tag — both should collapse to no
    # reserved space (see auto-hide-empty-columns.md) instead of showing a
    # trailing "1234-" dash or an empty gap.
    window.model.append_entries(
        [
            LogEntry("06-30 12:00:00.000", "1287", "", "I", "", "debug-output line one"),
            LogEntry("06-30 12:00:00.400", "1287", "", "W", "", "debug-output line two"),
        ]
    )
    _shot(window, "auto-hide-columns-before")
    # A later row brings a tag: the segment reappears from here on.
    window.model.append_entries(
        [LogEntry("06-30 12:00:01.000", "1287", "", "I", "MyTag", "now tagged")]
    )
    _shot(window, "auto-hide-columns-after")


def scenario_devices(window: MainWindow) -> None:
    # Inject fake devices directly so no adb/device is needed.
    window._populate_devices(FAKE_DEVICES)
    _shot(window, "devices")


def scenario_header_process_and_wrap(window: MainWindow) -> None:
    # The header strip (column-header-labels.md) must track show_process and
    # wrap, staying aligned with the rows in both modes at once.
    _seed(window, 4)
    window.model.merge_process_names({"1287": "com.example.app", "980": "com.android.wifi"})
    window.process_action.setChecked(True)
    window.log_delegate.wrap = True
    window._apply_row_height()
    _shot(window, "header-process-and-wrap")


def scenario_package_filter(window: MainWindow) -> None:
    # Seed rows from two PIDs, then keep only one PID (as the package filter does).
    _seed(window, 8)
    window.proxy.set_pids({"1287"})
    _shot(window, "package-filter")


def scenario_package_from_log(window: MainWindow) -> None:
    # Log-driven package selector: process names come from the log (here via a
    # merged ps snapshot), Load fills the dropdown, picking one sets a proc:
    # token that filters the view — no adb, no device.
    _seed(window, 8)
    window.model.merge_process_names({"1287": "com.example.app", "980": "com.android.wifi"})
    window.load_packages()  # dropdown now holds the log's process names
    window.package_box.setEditText("com.example.app")
    window.apply_package_filter()  # -> proc:com.example.app token
    _shot(window, "package-from-log")


def scenario_app_filter_merged(window: MainWindow) -> None:
    # Real winlog.processes.list_processes() (this machine's actual running
    # processes) merged with a couple of log-seen names, to sanity-check the
    # merge/marker path against a real Windows process list, not a fake one.
    window.model.merge_process_names({"1287": "com.example.app", "980": "explorer.exe"})
    window.load_packages()  # dropdown now holds log names + real running processes
    items = [window.package_box.itemText(i) for i in range(window.package_box.count())]
    marked = [i for i in items if i.endswith("●")]
    print(f"App box: {len(items)} total, {len(marked)} marked running: {marked}")
    print(f"Status: {window.statusBar().currentMessage()}")
    _shot(window, "app-filter-merged")


def scenario_regex_search(window: MainWindow) -> None:
    _seed(window, 8)
    window.proxy.set_search("Exception|Skipped", regex=True)
    _shot(window, "regex-search")


def scenario_time_range_filter(window: MainWindow) -> None:
    # SAMPLE's stamps run 12:34:56.001 -> .400; since: hides the two earliest
    # rows (and the unparseable banner line still passes through).
    _seed(window, 4)
    window._set_query_text("since:12:34:56.110")
    _shot(window, "time-range-filter")


def scenario_stack_trace_folding(window: MainWindow) -> None:
    # Seed a crash + stack frames, then fold: the header should show a ▶ glyph
    # and a "… N frames" hint, with the frames hidden below it.
    def _e(msg, lvl="E"):
        return LogEntry("06-30 12:34:56.220", "1287", "1342", lvl, "AndroidRuntime", msg)

    window.model.append_entries(
        [
            SAMPLE[0],
            _e("FATAL EXCEPTION: main"),
            _e("java.lang.RuntimeException: Unable to start activity"),
            _e("\tat android.app.ActivityThread.performLaunchActivity(ActivityThread.java:3200)"),
            _e("\tat android.app.ActivityThread.handleLaunchActivity(ActivityThread.java:3400)"),
            _e("\tat android.app.ActivityThread.-wrap11(Unknown Source:0)"),
            _e("\t... 27 more"),
            SAMPLE[6],
        ]
    )
    window.fold_action.setChecked(True)
    _shot(window, "stack-trace-folding")


def scenario_duplicate_count(window: MainWindow) -> None:
    # Seed a run of identical lines, then enable Collapse: the surviving
    # representative should show a ×N badge before its message.
    dup = LogEntry("06-30 12:00:00.000", "1287", "1287", "W", "GnssHal", "measurement dropped")
    window.model.append_entries([dup] * 6 + [SAMPLE[0]])
    window.collapse_action.setChecked(True)
    _shot(window, "duplicate-count")


def scenario_isolate(window: MainWindow) -> None:
    # Select the FATAL EXCEPTION row and isolate to it: the query bar should
    # read pid:<n> tag:AndroidRuntime, narrowing the view to just that process.
    _seed(window, 4)
    index = window.proxy.index(3, 0)
    window.table.setCurrentIndex(index)
    window._toggle_isolate(window._current_entry())
    _shot(window, "isolate")


SAMPLE_LOG_TEXT = "\n".join(
    [
        "06-30 12:34:56.001 1287 1287 I ActivityManager: Start proc com.example.app",
        "06-30 12:34:56.110 1287 1287 W Choreographer: Skipped 12 frames!",
        "06-30 12:34:56.220 1287 1342 E AndroidRuntime: FATAL EXCEPTION: main",
        "--------- beginning of crash",
    ]
)


def scenario_opened(window: MainWindow) -> None:
    from zlog.core.session import text_to_entries

    window.model.append_entries(text_to_entries(SAMPLE_LOG_TEXT))
    _shot(window, "opened")


def scenario_empty(window: MainWindow) -> None:
    window._update_placeholder()
    _shot(window, "empty")


def scenario_no_match(window: MainWindow) -> None:
    _seed(window, 4)
    window.proxy.set_search("zzz-nothing-matches", regex=False)
    window._update_placeholder()
    _shot(window, "no-match")


def scenario_two_tabs(window: MainWindow) -> None:
    # A single tab can't be closed, so its close (x) button is hidden; opening
    # a second tab should restore a real close button on both.
    _seed(window, 4)
    window._new_tab()
    _shot(window, "two-tabs")


def scenario_search_all_tabs(window: MainWindow) -> None:
    # docs/plans/cross-tab-search.md: seed two tabs, put a matching line in the
    # background one, and show the dialog with results populated (bypassing its
    # modal exec() loop, which would block this script).
    from zlog.ui.cross_tab_search_dialog import CrossTabSearchDialog

    window.model.append_entries(
        [LogEntry("06-30 12:00:00.000", "1", "1", "I", "T", "nothing interesting")]
    )
    window._new_tab()
    _seed(window)
    window.tab_bar.setCurrentIndex(0)

    tab_names = [window.tab_bar.tabText(i) for i in range(len(window._sessions))]
    dlg = CrossTabSearchDialog(window._sessions, tab_names, lambda *_: None, window)
    dlg.query_edit.setText("crash")
    dlg._run_search()
    dlg.show()
    _shot(dlg, "search-all-tabs")


def scenario_docker_attach(window: MainWindow) -> None:
    # docs/plans/docker-log-source.md: show the container picker populated —
    # Docker itself is never invoked here (see list_containers in
    # docker_dialog.py), just its pure view with a fake container list.
    from zlog.core.containers import Container
    from zlog.ui.docker_dialog import DockerDialog

    containers = [
        Container("a1b2c3d4e5f6", "web", "Up 5 minutes"),
        Container("f6e5d4c3b2a1", "worker", "Up 2 hours"),
    ]
    dlg = DockerDialog(containers, refresh=lambda: None, parent=window)
    dlg.show()
    _shot(dlg, "docker-attach")


def scenario_follow_folder(window: MainWindow) -> None:
    # docs/plans/directory-glob-follow.md: attach a DirFollower directly
    # (bypassing the folder/pattern dialogs) against a real temp directory
    # with a sample rotated-log file, and show the streaming tab state.
    import tempfile
    import time

    from zlog.ui.dir_follower import DirFollower

    tmp_dir = tempfile.mkdtemp(prefix="zlog-driver-")
    with open(os.path.join(tmp_dir, "app-1.log"), "w", encoding="utf-8") as fh:
        fh.write("06-30 12:00:00.000 1287 1287 I ActivityManager: Start proc\n")
        fh.write("06-30 12:00:01.000 1287 1287 W Choreographer: Skipped 12 frames!\n")

    reader = DirFollower(tmp_dir, "app-*.log")
    window.capture.attach(window._active, reader, stream_label="app-*.log")
    window._set_tab_label(window._active)
    window._set_streaming_controls()
    for _ in range(25):
        QApplication.processEvents()
        time.sleep(0.05)
    _shot(window, "follow-folder")
    reader.stop()


def scenario_listen_network(window: MainWindow) -> None:
    # docs/plans/network-log-source.md: a real NetworkReader on an ephemeral
    # loopback port, streaming a line from a real socket connection.
    import socket
    import time

    from zlog.net.reader import NetworkReader

    reader = NetworkReader("127.0.0.1", 0)
    window.capture.attach(window._active, reader, stream_label="tcp:127.0.0.1")
    for _ in range(20):
        QApplication.processEvents()
        if reader.port:
            break
        time.sleep(0.05)
    window._active.stream_label = f"tcp:{reader.port}"
    window._set_tab_label(window._active)

    client = socket.create_connection(("127.0.0.1", reader.port), timeout=2)
    client.sendall(b"06-30 12:00:00.000 1287 1287 I NetSource: hello from a socket\n")
    client.sendall(b"06-30 12:00:00.100 1287 1287 W NetSource: no adb, no file, just TCP\n")
    for _ in range(25):
        QApplication.processEvents()
        time.sleep(0.05)
    _shot(window, "listen-network")
    client.close()
    reader.stop()


def scenario_dark(window: MainWindow) -> None:
    window.apply_theme("Dark")
    _seed(window, 8)
    _shot(window, "dark")


def _guide_setup(window: MainWindow, dark: bool = False) -> None:
    if dark:
        window.apply_theme("Dark")
    window._populate_devices([Device("emulator-5554", "device")])
    _seed(window, 20)


def scenario_settings_capture(window: MainWindow) -> None:
    # SettingsDialog.exec() blocks; show it non-modally instead (same trick as
    # scenario_jank_summary below) so it can be grabbed like any other widget.
    from PySide6.QtWidgets import QDialog, QTabWidget

    QDialog.exec = lambda self: (self.show(), QApplication.processEvents(), 0)[-1]
    window._open_settings()
    dlg = next(w for w in QApplication.topLevelWidgets() if type(w).__name__ == "SettingsDialog")
    tabs = dlg.findChild(QTabWidget)
    for i in range(tabs.count()):
        if tabs.tabText(i) == "Capture":
            tabs.setCurrentIndex(i)
            break
    _shot(dlg, "settings-capture")


def scenario_crash_symbolication(window: MainWindow) -> None:
    # A Java/Kotlin obfuscated crash (deobfuscated via a loaded mapping.txt)
    # next to a native crash (symbolicated via a pre-populated cache, as if
    # addr2line had already resolved it), with the new Symbol bar visible.
    from zlog.core.proguard import parse_mapping

    def _e(msg, lvl="E", tag="AndroidRuntime"):
        return LogEntry("06-30 12:34:56.220", "1287", "1342", lvl, tag, msg)

    mapping_text = (
        "com.example.app.MainActivity -> com.example.app.a:\n"
        "    void onCreate(android.os.Bundle) -> a\n"
        "com.example.app.NetworkException -> com.example.app.b:\n"
    )
    window._symbolicator.mapping = parse_mapping(mapping_text)
    window._mapping_path = "mapping.txt"
    window.mapping_path_edit.setText("mapping.txt")
    window._symbolicator.native_cache[("libnative.so", "00001a2b")] = "crash_handler+32"
    window._symbols_dir = "symbols/"
    window.symbols_dir_edit.setText("symbols")

    window.model.append_entries(
        [
            SAMPLE[0],
            _e("FATAL EXCEPTION: main"),
            _e("com.example.app.b: Something went wrong"),
            _e("    at com.example.app.a.a(SourceFile:1)"),
            _e(
                "    #00 pc 00001a2b  /system/lib64/libnative.so (offset 0x1a2b)",
                lvl="F",
                tag="DEBUG",
            ),
            SAMPLE[6],
        ]
    )
    _shot(window, "crash-symbolication")


def scenario_log_formats(window: MainWindow) -> None:
    # LogFormatDialog.exec() blocks; show it non-modally instead (same trick
    # as scenario_settings_capture) so it can be grabbed like any other widget.
    from PySide6.QtWidgets import QDialog

    from zlog.core.logformat import LogFormat

    QDialog.exec = lambda self: (self.show(), QApplication.processEvents(), 0)[-1]
    window._log_formats = [
        LogFormat(
            name="MyProject",
            pattern=(
                r"^\[(?P<level>\w+)\]\[\w+\]"
                r"\[(?P<time>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})\] "
                r"\[(?P<tag>[^\]]+)\]:?\s*(?P<message>.*)$"
            ),
            level_aliases={"DEBUG": "D", "INFO": "I"},
        )
    ]
    window._open_log_format_dialog()
    dlg = next(w for w in QApplication.topLevelWidgets() if type(w).__name__ == "LogFormatDialog")
    dlg.list.setCurrentRow(dlg.list.count() - 1)  # the user format, past the builtins
    dlg.samples_edit.setPlainText(
        "[DEBUG][GLOTv3][2026-07-23 22:47:15.109] [Manager]: Timer fired(Logger.cpp:29)\n"
        "[INFO][IAP][2026-07-23 22:47:16.701] [IOSBilling] Push Request(iap_ios_billing.mm:350)"
    )
    _shot(dlg, "log-formats")


def scenario_adb_setup_prompt(window: MainWindow) -> None:
    from PySide6.QtWidgets import QMessageBox

    from zlog.ui.adb_setup_dialog import ask_adb_setup

    holder = {}

    def capture_exec(self):
        holder["box"] = self
        self.show()
        return 0

    QMessageBox.exec = capture_exec
    ask_adb_setup(window)
    _shot(holder["box"], "adb-setup-prompt")


def scenario_jank_summary(window: MainWindow) -> None:
    # _show_jank_summary's dialog is modal (dlg.exec() blocks), so make exec()
    # show non-modally instead — the dialog stays alive as a child of `window`
    # (QDialog(self)) even after the method returns, so it can be found and
    # grabbed like any other widget.
    from PySide6.QtWidgets import QDialog

    QDialog.exec = lambda self: (self.show(), QApplication.processEvents(), 0)[-1]

    def _jank(pid, n, t):
        return LogEntry(t, pid, "200", "W", "Choreographer", f"Skipped {n} frames!")

    window.model.append_entries(
        [
            _jank("100", 8, "06-30 12:00:00.000"),
            _jank("100", 20, "06-30 12:00:01.000"),
            _jank("200", 3, "06-30 12:00:02.000"),
        ]
    )
    window._show_jank_summary()
    dlg = window.findChildren(QDialog)[-1]
    _shot(dlg, "jank-summary")


def scenario_details(window: MainWindow) -> None:
    _seed(window, 4)
    # Select the FATAL EXCEPTION row to show its full message in the detail pane.
    index = window.proxy.index(3, 0)
    window.table.setCurrentIndex(index)
    window._update_detail(index)
    _shot(window, "details")


def scenario_json_autodetect(window: MainWindow) -> None:
    # docs/plans/json-field-filter.md: a line whose message embeds a JSON
    # object gets those keys parsed into fields, shown in the detail pane —
    # no user regex needed.
    window.model.append_entries(
        [
            LogEntry(
                "06-30 12:00:00.000",
                "1287",
                "1287",
                "I",
                "ApiClient",
                'request handled {"status": 200, "path": "/v1/users", "user": {"id": 42}}',
            )
        ]
    )
    window.json_autodetect_action.setChecked(True)
    index = window.proxy.index(0, 0)
    window.table.setCurrentIndex(index)
    window._update_detail(index)
    _shot(window, "json-autodetect")


def scenario_highlight(window: MainWindow) -> None:
    _seed(window, 8)
    window.model.set_tag_color("Choreographer", "#b3e5fc")
    window.table.viewport().update()
    _shot(window, "highlight")


def scenario_highlight_rules(window: MainWindow) -> None:
    # A persistent rule tints every FATAL EXCEPTION row even with an unrelated
    # search active (Highlight mode, so both stay visible) — proving the rule
    # doesn't depend on what's currently in the search box.
    _seed(window, 4)
    window.model.set_highlight_rules(
        [{"pattern": "FATAL EXCEPTION", "regex": False, "color": "#ff8a80"}]
    )
    window.search_mode_box.setCurrentIndex(1)  # Highlight
    window.search.setText("WifiService")
    _shot(window, "highlight-rules")


def scenario_inline_match_highlight(window: MainWindow) -> None:
    # Seed rows, switch to Highlight mode, and search a term that appears in
    # several messages — the row tint AND the matched-substring highlight
    # inside the message should both be visible.
    _seed(window, 3)
    window.search_mode_box.setCurrentIndex(1)  # Highlight
    window.search.setText("Exception")
    _shot(window, "inline-match-highlight")


def scenario_inline_match_highlight_wrap(window: MainWindow) -> None:
    # Same as inline-match-highlight, but with wrap mode on and the window
    # narrowed so the matched message actually wraps across multiple visual
    # lines — the highlighted span must still land on the right glyphs after
    # QTextLayout re-flows the text.
    window.resize(500, 400)
    window.model.append_entries(
        [
            LogEntry(
                "06-30 12:34:56.110",
                "1287",
                "1287",
                "W",
                "Choreographer",
                "Skipped 12 frames! The app may be doing too much work on its main "
                "thread, which is a common cause of jank and dropped frames overall.",
            )
        ]
    )
    window.log_delegate.wrap = True
    window.search_mode_box.setCurrentIndex(1)  # Highlight
    window.search.setText("thread")
    _shot(window, "inline-match-highlight-wrap")


def scenario_line_numbers(window: MainWindow) -> None:
    # Source-row line numbers in a left gutter (see gutter-line-numbers.md).
    _seed(window, 6)
    window.log_delegate.line_numbers = True
    window._apply_row_height()
    _shot(window, "line-numbers")


def scenario_font_family(window: MainWindow) -> None:
    # Pick a known monospace family; the log switches to it (see font-family-picker.md).
    _seed(window, 20)
    window._set_font_family("Courier New")
    _shot(window, "font-family")


def scenario_density_compact(window: MainWindow) -> None:
    # Compact density packs rows tighter than the default (see density-modes.md).
    _seed(window, 30)
    window._set_density("compact")
    _shot(window, "density-compact")


def scenario_density_comfortable(window: MainWindow) -> None:
    _seed(window, 20)
    window._set_density("comfortable")
    _shot(window, "density-comfortable")


def scenario_wrap_refit(window: MainWindow) -> None:
    # Wrap on + a long message, then narrow the window: the row must re-fit to
    # the smaller width (grow taller) without a manual scroll — resizeEvent ->
    # _schedule_wrap_fit does it. Grab after the resize settles.
    window.model.append_entries(
        [
            LogEntry(
                "06-30 12:34:56.110",
                "1287",
                "1287",
                "W",
                "Choreographer",
                "Skipped 12 frames! The app may be doing too much work on its main "
                "thread, which is a common cause of jank and dropped frames overall, "
                "so keep heavy work off the UI thread wherever you possibly can.",
            )
        ]
    )
    window.log_delegate.wrap = True
    window._apply_row_height()
    window.resize(520, 400)
    _shot(window, "wrap-refit")


def scenario_bookmarks(window: MainWindow) -> None:
    # Seed rows, bookmark a couple, and select one so the marker is visible
    # against both a selected and unselected row.
    _seed(window, 6)
    window.model.toggle_bookmark(2)
    window.model.toggle_bookmark(9)
    index = window.proxy.index(9, 0)
    window.table.setCurrentIndex(index)
    window.table.selectRow(9)
    _shot(window, "bookmarks")


def scenario_bookmark_notes(window: MainWindow) -> None:
    # docs/plans/bookmark-note-export.md: a multi-line note attached to a
    # bookmark shows (first line + ellipsis) in the Bookmarks dock, and the
    # dock is visible so the note preview can be checked against the row it
    # belongs to.
    _seed(window, 6)
    window.model.toggle_bookmark(2)
    window.model.set_bookmark_label(2, "Follow up: why did this frame skip?\nCheck GPU trace.")
    window.model.toggle_bookmark(4)  # left unlabeled, for contrast
    window.bookmarks_dock.setVisible(True)
    _shot(window, "bookmark-notes")


def scenario_watch_webhook(window: MainWindow) -> None:
    # docs/plans/watch-webhook-notify.md: the Watch Pattern dialog with all
    # three fields filled — pattern, run-command, and the new webhook URL.
    from zlog.ui.watch_dialog import WatchDialog

    dlg = WatchDialog(
        "FATAL EXCEPTION",
        "notify-send {tag} {message}",
        "https://hooks.example.com/services/T000/B000/xxx",
        parent=window,
    )
    dlg.show()
    _shot(dlg, "watch-webhook")


def scenario_incidents(window: MainWindow) -> None:
    # Seed a few reps of SAMPLE (each has one FATAL EXCEPTION line) so the
    # status-bar incident badge shows a nonzero count, then jump to the first
    # detected incident to show the navigation landing on it.
    _seed(window, 3)
    window._goto_incident(1)
    _shot(window, "incidents")


def scenario_match_nav(window: MainWindow) -> None:
    # Seed rows, search for a term that matches several, and step to one match
    # so the match label ("n/total") and row selection are both visible.
    _seed(window, 6)
    window.search.setText("Exception")
    window._goto_match(1)
    _shot(window, "match-nav")


def scenario_copy(window: MainWindow) -> None:
    # Seed rows, filter to W+ so the proxy shows a subset, select all visible rows,
    # and print the copied text to prove proxy->source mapping respects the filter.
    _seed(window, 2)
    window.proxy.set_min_level("W")
    window.table.selectAll()
    print("COPIED TEXT >>>")
    print(window._selected_text(), end="")
    print("<<< END")
    _shot(window, "copy")


def scenario_guide_streaming(window: MainWindow) -> None:
    _guide_setup(window)
    window.statusBar().showMessage("Streaming adb logcat (emulator-5554)…  1,204 lines")
    _shot(window, "guide-streaming")


def scenario_guide_dark(window: MainWindow) -> None:
    _guide_setup(window, dark=True)
    window.statusBar().showMessage("Streaming adb logcat (emulator-5554)…  1,204 lines")
    _shot(window, "guide-dark")


def scenario_guide_level(window: MainWindow) -> None:
    _guide_setup(window)
    window.level_box.setCurrentText("W")
    window.proxy.set_min_level("W")
    window.statusBar().showMessage("Showing Warning and above.")
    _shot(window, "guide-level")


def scenario_guide_package(window: MainWindow) -> None:
    _guide_setup(window)
    window.package_box.setEditText("com.example.app")
    window.proxy.set_pids({"1287"})
    window.statusBar().showMessage("Showing com.example.app (pid 1287).")
    _shot(window, "guide-package")


class _StubReader(QObject):
    batch_ready = Signal(list)
    error = Signal(str)

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def isRunning(self) -> bool:
        return True


def scenario_first_run(window: MainWindow) -> None:
    _shot(window, "first-run")
    window.presets_dock.show()
    _shot(window, "first-run-dock-empty")
    window._presets = [
        {"name": "Crashes", "query": "level:E tag:AndroidRuntime"},
        {"name": "A very long saved filter name " * 7, "query": "level:W"},
    ]
    window._rebuild_presets_list()
    _shot(window, "first-run-dock-presets")


def scenario_no_adb(window: MainWindow) -> None:
    window._on_device_list_failed("adb not found", missing=True, user_initiated=False)
    _shot(window, "no-adb")
    window.apply_theme("Dark")
    _shot(window, "no-adb-dark")
    window.apply_theme("Light")
    sess = window._active
    window.capture.attach(sess, _StubReader(), stream_label="Debug Output")
    window._set_streaming_controls()
    _shot(window, "no-adb-capturing")
    sess.want_stream = True
    window._on_stream_ended(sess)
    sess.reconnect_timer.stop()
    _shot(window, "no-adb-disconnected")


def scenario_dark_fields(window: MainWindow) -> None:
    from dataclasses import replace

    from zlog.ui.theme import THEMES
    from zlog.ui.theme_editor import ThemeEditorDialog

    _seed(window, 8)
    window.activateWindow()
    for name in ("Light", "Dark", "Solarized Dark", "Monokai"):
        slug = name.lower().replace(" ", "-")
        window.apply_theme(name)
        window.query.clear()
        window.table.setFocus()
        _shot(window, f"fields-{slug}")
        window.query.setFocus()
        _shot(window, f"fields-{slug}-focused")
        window._set_query_text("/(unclosed/")
        _shot(window, f"fields-{slug}-invalid")
    window.apply_theme("Light")
    faint = replace(THEMES["Light"], field_border="#cccccc")
    dialog = ThemeEditorDialog(faint, lambda _theme: None, window)
    dialog.show()
    _shot(dialog, "theme-editor-warning")


def scenario_header_idle(window: MainWindow) -> None:
    _seed(window, 8)
    window._populate_devices(FAKE_DEVICES)
    for name in ("Light", "Dark"):
        window.apply_theme(name)
        _shot(window, f"header-idle-{name.lower()}")
    window.apply_theme("Light")
    window.devctl.devices = []
    window.device_box.clear()
    window.device_box.addItem("No devices", None)
    window.device_box.setEnabled(False)
    window._update_start_enabled()
    _shot(window, "header-idle-no-devices")


def scenario_header_streaming(window: MainWindow) -> None:
    _seed(window, 8)
    window._populate_devices(FAKE_DEVICES)
    window.capture.attach(window._active, _StubReader(), serial="emulator-5554")
    window._set_streaming_controls()
    for name in ("Light", "Dark", "Solarized Dark", "Monokai"):
        window.apply_theme(name)
        _shot(window, f"header-streaming-{name.lower().replace(' ', '-')}")
    for name in ("Light", "Dark"):
        window.apply_theme(name)
        window.pause_btn.click()
        _shot(window, f"header-streaming-paused-{name.lower()}")
        window.pause_btn.click()
        window.follow_btn.setChecked(False)
        _shot(window, f"header-streaming-follow-off-{name.lower()}")
        window.follow_btn.setChecked(True)


def scenario_symbols_popup(window: MainWindow) -> None:
    _seed(window, 8)
    for name in ("Light", "Dark"):
        slug = name.lower()
        window.apply_theme(name)
        window.mapping_path_edit.clear()
        window.symbols_dir_edit.clear()
        window.symbols_btn.click()
        _shot(window.symbols_popup, f"symbols-popup-empty-{slug}")
        window.mapping_path_edit.setText("mapping.txt")
        _shot(window.symbols_popup, f"symbols-popup-mapping-{slug}")
        window.symbols_dir_edit.setText("a-very-long-native-symbols-folder-name-arm64-v8a")
        window.symbolicate_check.setChecked(False)
        _shot(window.symbols_popup, f"symbols-popup-both-off-{slug}")
        window.symbols_popup.close()
        window.symbolicate_check.setChecked(True)
        _shot(window, f"symbols-popup-button-{slug}")


CRASH_TEXT = """Process: com.example.shop
PID: 4242
Package: com.example.shop v12 (1.2)
Foreground: Yes
Build: google/pixel/pixel:14/AP1A/1:user/release-keys

a.b: Cart is empty
\tat a.a.a(SourceFile:1)
\tat android.os.Handler.dispatchMessage(Handler.java:106)
\tat android.os.Looper.loop(Looper.java:288)
\tat android.app.ActivityThread.main(ActivityThread.java:8061)
"""
TOMBSTONE_TEXT = """*** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***
Build fingerprint: 'google/pixel/pixel:14/AP1A/1:user/release-keys'
ABI: 'arm64'
pid: 77, tid: 80, name: RenderThread  >>> com.example.game <<<
signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0000000000000000
backtrace:
      #00 pc 0000000000001a2b  /data/app/com.example.game/libnative.so (offset 0x1000)
      #01 pc 000000000009c3d4  /apex/com.android.runtime/lib64/bionic/libc.so (abort+164)
"""
CRASH_MAPPING = """com.example.shop.Cart -> a.a:
    void checkout() -> a
com.example.shop.CartException -> a.b:
"""


class _StandInCrashSource:
    device_label = "emulator-5554"
    empty_message = (
        "No saved crash reports on this phone. Android usually keeps them for about 3 days."
    )

    def __init__(self, reports=(), notice="", error="", held=False):
        from zlog.core.crash_reports import CrashReportList

        self._result = CrashReportList(tuple(reports), notice)
        self._error = error
        self._gate = threading.Event()
        if not held:
            self._gate.set()

    def list_reports(self):
        from zlog.core.crash_reports import CrashReportError

        self._gate.wait()
        if self._error:
            raise CrashReportError(self._error)
        return self._result

    def read_report(self, report):
        return report.text or ""

    def cancel(self) -> None:
        self._gate.set()


def _crash_samples():
    from zlog.core.crash_reports import CrashReport

    return [
        CrashReport(
            "1",
            "2026-12-30 10:11:12",
            "com.example.shop",
            "Crash",
            "a.b: Cart is empty",
            CRASH_TEXT,
        ),
        CrashReport(
            "2",
            "2026-12-30 09:40:03",
            "com.example.game",
            "Tombstone",
            "signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0000000000000000",
            TOMBSTONE_TEXT,
            "arm64-v8a",
        ),
        CrashReport(
            "3",
            "2026-12-29 18:02:55",
            "com.example.mail",
            "Not responding",
            "Input dispatching timed out (5001ms)",
            "Process: com.example.mail\nSubject: Input dispatching timed out (5001ms)",
        ),
        _crash_log_sample(),
    ]


def _crash_log_sample():
    from zlog.core.crash_reports import CrashReport

    lines = "\n".join(
        f"12-30 10:11:12.{n:03}  4242  4242 E AndroidRuntime: {text}"
        for n, text in enumerate(("FATAL EXCEPTION: main", "a.b: Cart is empty", "\tat a.a.a(S:1)"))
    )
    return CrashReport("log", "", "", "Crash log", "Recent crash lines from every app", lines)


def _crash_dialog(window: MainWindow, source, app_filter: str = "", settle: bool = True):
    from zlog.core.proguard import parse_mapping
    from zlog.ui.crash_reports_dialog import CrashReportsDialog

    window._symbolicator.mapping = parse_mapping(CRASH_MAPPING)
    frame = ("libnative.so", "0000000000001a2b")
    window._report_symbols.native_cache("arm64-v8a")[frame] = "crash_handler+32"
    dialog = CrashReportsDialog(
        source,
        window._report_symbols,
        window.redact_action.isChecked,
        lambda _text, _abi: None,
        window._make_log_font(),
        app_filter,
        window,
    )
    dialog.show()
    while settle and dialog._job is not None:
        QApplication.processEvents()
    return dialog


def _shot_crash_dialog(window: MainWindow, dialog, name: str) -> None:
    for theme in ("Light", "Dark"):
        window.apply_theme(theme)
        _shot(dialog, f"{name}-{theme.lower()}")
    dialog.close()


def scenario_crash_reports(window: MainWindow) -> None:
    dialog = _crash_dialog(window, _StandInCrashSource(_crash_samples()))
    _shot_crash_dialog(window, dialog, "crash-reports")


def scenario_crash_reports_native(window: MainWindow) -> None:
    dialog = _crash_dialog(window, _StandInCrashSource(_crash_samples()))
    dialog.table.selectRow(1)
    _shot_crash_dialog(window, dialog, "crash-reports-native")


def scenario_crash_reports_loading(window: MainWindow) -> None:
    dialog = _crash_dialog(window, _StandInCrashSource(held=True), settle=False)
    _shot_crash_dialog(window, dialog, "crash-reports-loading")


def scenario_crash_reports_empty(window: MainWindow) -> None:
    _shot_crash_dialog(window, _crash_dialog(window, _StandInCrashSource()), "crash-reports-empty")


def scenario_crash_reports_error(window: MainWindow) -> None:
    error = (
        "The phone hasn't allowed this PC. Unlock it, accept the USB debugging prompt, "
        "then press Refresh."
    )
    dialog = _crash_dialog(window, _StandInCrashSource(error=error))
    _shot_crash_dialog(window, dialog, "crash-reports-error")


def scenario_crash_reports_partial(window: MainWindow) -> None:
    notice = "The phone refused to share its saved crash reports, so only the crash log is shown."
    dialog = _crash_dialog(window, _StandInCrashSource([_crash_log_sample()], notice))
    _shot_crash_dialog(window, dialog, "crash-reports-partial")


def scenario_crash_reports_no_match(window: MainWindow) -> None:
    source = _StandInCrashSource(_crash_samples()[:3])
    _shot_crash_dialog(window, _crash_dialog(window, source, "zzz"), "crash-reports-no-match")


def scenario_crash_reports_long(window: MainWindow) -> None:
    from zlog.core.crash_reports import CrashReport

    app = "com.example." + "averylongpackagename" * 10
    reason = "java.lang.IllegalStateException: " + "a very long reason " * 12
    arabic = "java.lang.Error: سلة التسوق فارغة"
    vietnamese = "java.lang.Error: Giỏ hàng của bạn đang trống"
    reports = [
        CrashReport(
            "1",
            "2026-12-30 10:11:12",
            app,
            "Crash",
            reason,
            f"Process: {app}\n\n{reason}\n{arabic}\n{vietnamese}\n購物車是空的",
        ),
        CrashReport("2", "2026-12-30 10:11:11", "com.example.arabic", "Crash", arabic, arabic),
        CrashReport("3", "2026-12-30 10:11:10", "com.example.viet", "Crash", vietnamese, "x"),
    ]
    notice = "This notice is about forty percent longer than the ones zLog shows today. " * 3
    dialog = _crash_dialog(window, _StandInCrashSource(reports, notice.strip()))
    _shot_crash_dialog(window, dialog, "crash-reports-long")


def scenario_crash_reports_saved(window: MainWindow) -> None:
    from PySide6.QtWidgets import QFileDialog

    dialog = _crash_dialog(window, _StandInCrashSource(_crash_samples()))
    with tempfile.TemporaryDirectory(prefix="zlog-driver-") as folder:
        QFileDialog.getSaveFileName = lambda _parent, _title, name, _kinds: (
            os.path.join(folder, name),
            "",
        )
        dialog.save()
    _shot_crash_dialog(window, dialog, "crash-reports-saved")


APP_FILES = {
    "cache": {},
    "databases": {"shop.db": 96_000},
    "files": {"log.txt": 48_213, "old": {"log.1.txt": 1_204_224, "older": {}}},
    "shared_prefs": {"settings.xml": 1_432},
    "crash.log": 20_480,
    "lib": "link",
    "session.bin": 3_460_301,
}


class _StandInFiles:
    device_label = "emulator-5554"
    takes_paths = True

    def __init__(self, tree, notice="", error=None, held_at=""):
        from zlog.core.device_files import DevicePlace

        self.places = (
            DevicePlace("private", "App's private files", True),
            DevicePlace("shared", "App's shared files", True),
            DevicePlace("storage", "Device storage", False),
        )
        self._tree = tree
        self._notice = notice
        self._error = error
        self._held_at = held_at
        self.reached = threading.Event()

    def list_apps(self, token):
        from zlog.core.device_files import DeviceApps

        return DeviceApps(("com.example.game", "com.example.mail", "com.example.shop"))

    def open_place(self, place, app):
        from zlog.core.device_files import DeviceLocation

        if place.id == "private":
            return DeviceLocation("", app)
        return DeviceLocation(f"/sdcard/Android/data/{app}" if place.needs_app else "/sdcard")

    def locate(self, text):
        from zlog.core.device_files import DeviceLocation

        return DeviceLocation(text)

    def display_path(self, location):
        if not location.app:
            return location.path
        return f"/data/data/{location.app}/{location.path}".rstrip("/")

    def list_folder(self, location, token):
        from zlog.core.device_files import DeviceFile, FolderListing

        time.sleep(0.12)
        self._hold(f"list {location.path}", token)
        if self._error is not None:
            raise self._error
        entries = []
        for number, (name, value) in enumerate(self._folder(location).items()):
            kind, size = "file", value
            if not isinstance(value, int):
                kind, size = value if isinstance(value, str) else "folder", 4096
            entries.append(DeviceFile(name, kind, size, 1_798_700_000 - number * 86_000))
        return FolderListing(tuple(entries), self._notice)

    def copy_file(self, location, target, on_bytes, token):
        from zlog.core.device_files import DeviceLocation

        above, _, name = location.path.rpartition("/")
        size = self._folder(DeviceLocation(above, location.app))[name]
        target.write_bytes(b"x")
        on_bytes(size // 2)
        time.sleep(0.12)
        on_bytes(0)
        self._hold(f"copy {location.path}", token)
        on_bytes(size - size // 2)

    def _folder(self, location):
        folder = self._tree
        for name in filter(None, location.path.split("/")):
            folder = folder.get(name, folder)
        return folder

    def _hold(self, step, token):
        if step == self._held_at:
            self.reached.set()
            released = threading.Event()
            with token.attached(released.set):
                released.wait()
            token.raise_if_cancelled()


def _spin_until(condition) -> None:
    while not condition():
        QApplication.processEvents()
        time.sleep(0.005)


def scenario_device_files(window: MainWindow) -> None:
    from PySide6.QtWidgets import QFileDialog

    from zlog.core.device_files import DeviceFileError, ItemRefused
    from zlog.ui.file_explorer import FileExplorer

    def explorer(source, app="com.example.shop", settle=True):
        dialog = FileExplorer(source, app, lambda _path: None, window)
        dialog.show()
        if settle:
            _spin_until(lambda: dialog._listing_job is None and dialog._apps_job is None)
        return dialog

    def shot(dialog, name, themes=("Light",)):
        for theme in themes:
            window.apply_theme(theme)
            _shot(dialog, f"device-files-{name}-{theme.lower()}")
        window.apply_theme("Light")
        dialog.reject()
        dialog.close()

    def select(dialog, *names):
        dialog.table.clearSelection()
        flags = QItemSelectionModel.Select | QItemSelectionModel.Rows
        for row in range(dialog.model.rowCount()):
            if dialog.model.entry(row).name in names:
                dialog.table.selectionModel().select(dialog.model.index(row, 0), flags)

    both = ("Light", "Dark")
    dialog = explorer(_StandInFiles(APP_FILES))
    select(dialog, "files", "crash.log")
    shot(dialog, "app", both)

    refused = ItemRefused(
        "Android opens private files only for debuggable builds, and this build of "
        "com.example.shop isn't one. Try App's shared files."
    )
    shot(explorer(_StandInFiles({}, error=refused)), "refused", both)
    shot(explorer(_StandInFiles(APP_FILES), app=""), "no-app")
    shot(explorer(_StandInFiles(APP_FILES, held_at="list "), settle=False), "loading")
    shot(explorer(_StandInFiles({})), "empty")
    notice = "Some items here could not be read, so this list is incomplete."
    shot(explorer(_StandInFiles(APP_FILES, notice)), "partly-read")
    lost = DeviceFileError("The phone is no longer connected. Reconnect it, then press Refresh.")
    shot(explorer(_StandInFiles({}, error=lost)), "disconnected")

    long_name = "a very long file name " * 9 + "ab"
    names = {
        long_name: 12_000,
        "Giỏ hàng của bạn.log": 2_048,
        "購物車是空的.txt": 900,
        "سلة التسوق فارغة.txt": 1_100,
        "two\nlines.txt": 10,
        "broken\ufffd": "unreadable",
    }
    shot(explorer(_StandInFiles(names)), "names")

    with tempfile.TemporaryDirectory(prefix="zlog-driver-") as folder:

        def pick_new_folder(_parent, _title, _start):
            picked = Path(tempfile.mkdtemp(dir=folder), "Phone files")
            picked.mkdir()
            return str(picked)

        QFileDialog.getExistingDirectory = pick_new_folder

        def copying(tree, *names, held_at=""):
            source = _StandInFiles(tree, held_at=held_at)
            dialog = explorer(source)
            select(dialog, *names)
            dialog.copy()
            _spin_until(source.reached.is_set if held_at else lambda: not dialog.is_copying)
            return dialog

        shot(copying(APP_FILES, "crash.log", "files", held_at="list files/old/older"), "counting")
        shot(copying(APP_FILES, "session.bin", "files", held_at="copy session.bin"), "copying")
        shot(copying(APP_FILES, "crash.log"), "copied")
        shot(copying(APP_FILES, "files", "lib", "crash.log"), "copied-problems")
        dialog = copying(APP_FILES, "crash.log", "session.bin", held_at="copy session.bin")
        dialog.cancel_copy()
        _spin_until(lambda: not dialog.is_copying)
        shot(dialog, "cancelled")


class _StandInDownload:
    def __init__(self, hold=False, size=8_824_605, read=3_250_000):
        self.headers = {"Content-Length": str(size)}
        self.gate = threading.Event()
        if not hold:
            self.gate.set()
        self._parts = [bytes(read), b""]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, _size):
        if len(self._parts) == 1:
            self.gate.wait()
        return self._parts.pop(0)


def _ios_setup(window: MainWindow, name: str) -> None:
    import hashlib
    import io
    import zipfile

    from zlog.ui import adb_fetcher, ios_setup_dialog

    checking = threading.Event()
    if name != "checking":
        checking.set()
    service_ready = name in ("ready", "installed")
    ios_setup_dialog.device_service_ready = lambda: checking.wait() and service_ready
    download = _StandInDownload(hold=name in ("downloading", "cancelling", "cancelled"))
    if name == "installed":
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("ios.exe", b"program")
        download._parts = [buffer.getvalue(), b""]
        ios_setup_dialog.GO_IOS_SHA256 = hashlib.sha256(buffer.getvalue()).hexdigest()
    adb_fetcher.urlopen = lambda *_args, **_kwargs: download

    with tempfile.TemporaryDirectory(prefix="zlog-driver-") as folder:
        if name == "ready":
            tool = Path(folder, "go-ios")
            tool.mkdir()
            (tool / "ios.exe").write_bytes(b"program")
        setting = ""
        if name == "bad-folder":
            setting = r"C:\Users\Nguyễn Văn A\Documents\công cụ" + r"\iphone-tools-folder" * 9
        dialog = ios_setup_dialog.IosSetupDialog(lambda: setting, folder, window)
        dialog.show()

        def settled():
            return dialog._check is None and not dialog.is_downloading

        if name != "checking":
            _spin_until(settled)
        if name in ("downloading", "cancelling", "cancelled", "error", "installed"):
            dialog.download()
            _spin_until(lambda: dialog._bytes[0] > 0)
            if name == "cancelling":
                dialog._fetcher.finished.disconnect(dialog._on_fetch_finished)
            if name in ("cancelling", "cancelled"):
                dialog.cancel_download()
            if name == "cancelled":
                download.gate.set()
            if download.gate.is_set():
                _spin_until(settled)
        themes = ("Light", "Dark") if name in ("missing", "ready") else ("Light",)
        for theme in themes:
            window.apply_theme(theme)
            _shot(dialog, f"ios-setup-{name}-{theme.lower()}")
        if name == "cancelling":
            dialog._fetcher.finished.connect(dialog._on_fetch_finished)
        dialog.close()
        checking.set()
        download.gate.set()
        _spin_until(lambda: not ios_setup_dialog._live_jobs)


IPHONE_SAMPLE = [
    LogEntry("12-26 21:32:46.314", "73", "5", "I", "SpringBoard", "Showing the lock screen"),
    LogEntry("12-26 21:32:46.320", "214", "9", "W", "nearbyd", "Session has no peers yet"),
    LogEntry("12-26 21:32:46.402", "1187", "31", "E", "ExampleShop", "Cart could not be loaded"),
    LogEntry("12-26 21:32:46.511", "0", "0", "D", "kernel", "AppleBCMWLAN: link quality 82"),
]


class _StubIphoneReader(_StubReader):
    stream_ended = Signal()
    process_names = Signal(dict)

    def __init__(self, serial, _tool_dir):
        super().__init__()
        self.serial = serial


def scenario_iphone_streaming(window: MainWindow) -> None:
    from zlog.ui import ios_devices

    serial = "ios:00008120-000000000000"
    ready = Device(serial, "device", "iPhone của Lan")
    gate = threading.Event()
    gate.set()
    answer = [ready]

    def list_phones(_folder, stop):
        while not gate.wait(0.05):
            if stop.is_set():
                raise InterruptedError("cancelled")
        if answer and isinstance(answer[0], Exception):
            raise answer[0]
        return list(answer)

    def look() -> None:
        window.refresh_devices()
        _spin_until(lambda: not window.iphones.busy)

    def pick(text) -> None:
        window.device_box.setCurrentIndex(window.device_box.findText(text))

    ios_devices.list_ios_devices = list_phones
    ios_devices.IosLogReader = _StubIphoneReader
    window._ios_tool_dir = "go-ios"
    ios_devices.has_ios_tool = lambda _folder: True
    ios_devices.ios_supported = lambda _name: True
    window._refresh_adb_devices = lambda _user_initiated: window._populate_devices(FAKE_DEVICES[:1])

    gate.clear()
    window.refresh_devices()
    _shot(window, "iphone-looking")
    gate.set()
    _spin_until(lambda: not window.iphones.busy)

    answer[0] = Device(serial, "unauthorized")
    look()
    pick("iPhone (tap Trust on the iPhone)")
    _shot(window, "iphone-picker-untrusted")

    answer[0] = RuntimeError("usbmuxd is not running")
    look()
    _shot(window, "iphone-list-failed")

    answer[0] = ready
    look()
    window._set_adb_missing(True)
    _shot(window, "iphone-no-adb")
    window._set_adb_missing(False)

    pick("iPhone của Lan (iPhone)")
    window.start()
    window.reader.process_names.emit({row.pid: row.tag for row in IPHONE_SAMPLE})
    window.reader.batch_ready.emit(IPHONE_SAMPLE * 4)
    for theme in ("Light", "Dark"):
        window.apply_theme(theme)
        _shot(window, f"iphone-streaming-{theme.lower()}")
    window.apply_theme("Light")

    window.model.clear()
    answer.clear()
    window.reader.stream_ended.emit()
    _spin_until(lambda: not window.iphones.busy)
    window._active.reconnect_timer.stop()
    _shot(window, "iphone-disconnected")
    window.stop()

    answer.append(Device(serial, "device", ("Điện thoại của Lan " * 11)[:200].strip()))
    look()
    pick(answer[0].label)
    window.start()
    _shot(window, "iphone-long-name")
    window.close()


SCENARIOS = {
    "smoke": scenario_smoke,
    "header-idle": scenario_header_idle,
    "header-streaming": scenario_header_streaming,
    "symbols-popup": scenario_symbols_popup,
    "crash-reports": scenario_crash_reports,
    "crash-reports-native": scenario_crash_reports_native,
    "crash-reports-loading": scenario_crash_reports_loading,
    "crash-reports-empty": scenario_crash_reports_empty,
    "crash-reports-error": scenario_crash_reports_error,
    "crash-reports-partial": scenario_crash_reports_partial,
    "crash-reports-no-match": scenario_crash_reports_no_match,
    "crash-reports-long": scenario_crash_reports_long,
    "crash-reports-saved": scenario_crash_reports_saved,
    "device-files": scenario_device_files,
    **{
        f"ios-setup-{name}": partial(_ios_setup, name=name)
        for name in (
            "missing",
            "ready",
            "checking",
            "downloading",
            "cancelling",
            "cancelled",
            "error",
            "installed",
            "bad-folder",
        )
    },
    "iphone-streaming": scenario_iphone_streaming,
    "first-run": scenario_first_run,
    "no-adb": scenario_no_adb,
    "dark-fields": scenario_dark_fields,
    "auto-hide-columns": scenario_auto_hide_columns,
    "header-process-and-wrap": scenario_header_process_and_wrap,
    "populated": scenario_populated,
    "filtered": scenario_filtered,
    "devices": scenario_devices,
    "package-filter": scenario_package_filter,
    "package-from-log": scenario_package_from_log,
    "app-filter-merged": scenario_app_filter_merged,
    "regex-search": scenario_regex_search,
    "time-range-filter": scenario_time_range_filter,
    "isolate": scenario_isolate,
    "duplicate-count": scenario_duplicate_count,
    "stack-trace-folding": scenario_stack_trace_folding,
    "opened": scenario_opened,
    "two-tabs": scenario_two_tabs,
    "search-all-tabs": scenario_search_all_tabs,
    "docker-attach": scenario_docker_attach,
    "follow-folder": scenario_follow_folder,
    "listen-network": scenario_listen_network,
    "dark": scenario_dark,
    "empty": scenario_empty,
    "no-match": scenario_no_match,
    "copy": scenario_copy,
    "bookmarks": scenario_bookmarks,
    "bookmark-notes": scenario_bookmark_notes,
    "watch-webhook": scenario_watch_webhook,
    "json-autodetect": scenario_json_autodetect,
    "incidents": scenario_incidents,
    "match-nav": scenario_match_nav,
    "highlight": scenario_highlight,
    "highlight-rules": scenario_highlight_rules,
    "jank-summary": scenario_jank_summary,
    "inline-match-highlight": scenario_inline_match_highlight,
    "inline-match-highlight-wrap": scenario_inline_match_highlight_wrap,
    "wrap-refit": scenario_wrap_refit,
    "font-family": scenario_font_family,
    "line-numbers": scenario_line_numbers,
    "density-compact": scenario_density_compact,
    "density-comfortable": scenario_density_comfortable,
    "details": scenario_details,
    "settings-capture": scenario_settings_capture,
    "log-formats": scenario_log_formats,
    "crash-symbolication": scenario_crash_symbolication,
    "adb-setup-prompt": scenario_adb_setup_prompt,
    "guide-streaming": scenario_guide_streaming,
    "guide-dark": scenario_guide_dark,
    "guide-level": scenario_guide_level,
    "guide-package": scenario_guide_package,
}


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    if name not in SCENARIOS:
        print(f"unknown scenario {name!r}; choose from: {', '.join(SCENARIOS)}")
        return 2
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    with tempfile.TemporaryDirectory(prefix="zlog-driver-settings-") as profile:
        MainWindow._settings_path = lambda self: Path(profile) / "settings.json"
        window = MainWindow()
        window.resize(1100, 700)
        window.show()
        app.processEvents()
        SCENARIOS[name](window)
    return 0


if __name__ == "__main__":
    sys.exit(main())
