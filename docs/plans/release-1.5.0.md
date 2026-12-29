# zLog v1.5.0: header refresh, crash reports, file explorer and iPhone support

_Created 2026-12-26 by the project manager from the maintainer's decisions. Replaces nothing. Each code step goes through the devflow agent team via its skill._

## Goals

1. The header shows what is used every minute, with one clearly primary action, and the rare symbol controls stop costing a row.
2. An Android app's saved crash reports can be fetched and read in zLog.
3. Files and folders on an Android device can be browsed, and downloaded or copied to the PC.
4. Ship **1.5.0** by hand as **Release** says, when the maintainer says the app is good enough.
5. An iPhone plugged in by USB shows up in the device picker. Its live logs, its crash reports and its apps' files can be read in zLog, on Windows.
6. A saved log from This PC or Launch App reopens with its fields.

## Decisions

| # | Question | Default | Why | Confirm? |
|---|---|---|---|---|
| D1 | Which log command? | the go-ios command that works without a tunnel and gives a level; if two do, the one that gives fractions of a second | `syslog --parse` is reported to give whole seconds only | no |
| D2 | How does a user get go-ios? | **File → Set up iPhone…**, never offered unasked | Android and Windows users should not be nagged | no |
| D3 | Which copy of go-ios is used? | the folder set in Settings, else the downloaded copy; PATH is not searched | its program is called `ios`, too general a name to trust | no |
| D4 | iOS levels in zLog | Debug D; Info, Notice and Default I; Warning W; Error E; Fault, Critical, Alert and Emergency F; any other I | keeps `level:` meaningful | no |
| D5 | Tag and app name | tag is the subsystem when the line has one, else the process name; `proc:` and the App box use the process name | matches how Android rows read | no |
| D6 | Times | the phone's own time as `MM-DD HH:MM:SS.mmm`, `.000` when only seconds are given; a UTC time is converted to the PC's time zone | `since:` and `until:` need this form | no |
| D7 | A message with line breaks | one row per line, each with the same time, pid, level and tag | logcat reads this way, and a saved log is one line per row | no |

## Who does what

| Step | Who | How |
|---|---|---|
| 1 Header refresh | coding session | `/devflow:add-feature` |
| 2 Release 1.5.0 | maintainer | by hand; the maintainer names the version |
| 3 Android crash reports | coding session | `/devflow:add-feature` |
| 4 Android file explorer | coding session | `/devflow:add-feature` |
| 5 iPhone section in the guide | coding session | `/devflow:add-feature` |
| 6 Try go-ios on a real iPhone | coding session + maintainer | `/devflow:add-feature`; the maintainer runs the commands |
| 7 Fix: logs without a thread ID reopen unparsed | coding session | `/devflow:fix-bug` |
| 8 Get go-ios on demand | coding session | `/devflow:add-feature` |
| 9 iPhone log reader | coding session | `/devflow:add-feature` |
| 10 iPhones in the device picker | coding session | `/devflow:add-feature` |
| 11 iPhone crash reports | coding session | `/devflow:add-feature` |
| 12 iPhone app files | coding session | `/devflow:add-feature` |
| 13 Fix: a rejected second sender stops the TCP listener | coding session | `/devflow:fix-bug` |

## Review Focus

- **R1** An iPhone's serial is handed to `adb`: on Start, reconnect, Clear device, Capture dumpsys, process names, the native symbol lookup or the merged view.
- **R2** A saved iPhone log reopens with its time, level or tag lost.
- **R3** A slow or hung go-ios freezes the window at launch, on Refresh or while waiting to reconnect.
- **R4** Someone who never set up iPhone support notices a change: a process runs, a prompt appears, or the picker's choice moves.
- **R5** zLog changes something on the iPhone, including removing crash reports by copying them, or a file name from the phone writes outside the chosen PC folder.

## Steps

### 1 — Header refresh

_Added 2026-12-26 from the maintainer's decision._

Finish [ui-header-refresh.md](ui-header-refresh.md), which holds the findings and the design approved on 2026-12-25 and 2026-12-26. Where its "Open questions" section differs from its M2 or Design table, that section wins. The code is partly written and uncommitted in the working tree: build on it, never revert it. Set that plan's status to Done when this step lands, and archive it as `docs/plans/README.md` says.

Behaviour map: SO-12, FI-09, FI-10, VI-04, VI-05, VI-11, ST-09.

**Files:** `src/zlog/ui/build.py`, `src/zlog/ui/main_window.py`, `src/zlog/ui/menus.py`, `src/zlog/ui/query_line_edit.py`, `src/zlog/ui/theme.py`, `src/zlog/ui/theme_editor.py`, `src/zlog/ui/header_controls.py` (new), `src/zlog/ui/icons.py` (new), `src/zlog/ui/symbols_popup.py` (new), `src/zlog/core/theme.py`, `src/zlog/core/theme_io.py`, `.claude/skills/run-zlog/scripts/driver.py`, `tests/test_header.py` (new), `tests/test_icons.py` (new), `tests/test_match_nav.py` (new), `tests/test_symbols_popup.py` (new), `tests/test_dir_follower.py`, `tests/test_empty_state.py`, `tests/test_file_follower.py`, `tests/test_follow_scroll.py`, `tests/test_main_window_adb.py`, `tests/test_main_window_dbwin.py`, `tests/test_main_window_evtlog.py`, `tests/test_main_window_settings.py`, `tests/test_package_selector.py`, `tests/test_settings_dialog.py`, `tests/test_theme.py`, `tests/test_theme_io.py`, `docs/BEHAVIOUR.md`, `docs/DESIGN.md`, `docs/GUIDE.md`, `README.md`.
**Needs** nothing.
**Done when** the tests the map rows above name pass; the header behaves the same for every source (device, This PC, followed file, Docker, network); the screenshots `header-idle`, `header-streaming` and `symbols-popup` read correctly in Light and Dark; the **Verify** commands and CI are green.

**Tried:** 2026-12-26 implementer used both fix rounds: 606 passed, 1 failed; the failing test passes with its own file, and the implementer saw it fail the same way on the untouched code in that order (not independently checked).

### 2 — Release 1.5.0

_Added 2026-12-26 from the maintainer's decision._

Release by hand as **Release** in `.claude/devflow.md` says, including its Checklist. The human checks still open from the chrome refresh (listed in `docs/STATUS.md`) are done here if not before.

**Files:** `CHANGELOG.md`, `src/zlog/__init__.py`, `pyproject.toml`, `uv.lock`.
**Needs** 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, plus green CI.
**Gate:** the maintainer says the app is good enough to release.
**Done when** v1.5.0 is published with `zlog-v1.5.0-win64.zip` and the Checklist is ticked.

### 3 — Android crash reports

_Added 2026-12-26 from user feedback and the maintainer's decision._

Users want to get an Android app's crash reports through zLog, beyond what scrolls past in the live log. Not designed yet. The design settles, for the maintainer to approve: what counts as a crash report (the crash log buffer, the system's saved reports, tombstones, a bugreport), what is readable on a normal, unrooted device, and how a report is shown and saved. `src/zlog/core/native_trace.py` and `native_symbols.py` already handle native traces, and loaded mappings deobfuscate crash traces (VI-04). Android only here; step 11 adds iPhones. By the maintainer's decision the dialog has no `adb` built into it: fetching stays behind the `adb` module, so another kind of device can supply reports.

Behaviour map: a new entry for fetching crash reports; VI-04 for how fetched traces are deobfuscated.

**Files:** `src/zlog/adb/crash_reports.py` (new), `src/zlog/ui/crash_reports_dialog.py` (new), `src/zlog/ui/menus.py`, `src/zlog/ui/main_window.py`, `tests/test_adb_crash_reports.py` (new), `tests/test_crash_reports_dialog.py` (new), `docs/BEHAVIOUR.md`, `docs/GUIDE.md`, `src/zlog/core/crash_reports.py` (new).
**Interfaces:** produces `CrashReportSource` in `src/zlog/core/crash_reports.py`, the type the dialog takes, for step 11.
**Needs** 1.
**Escalate:** it runs `adb` commands.
**Gate:** the maintainer approves the design at the design stop.
**Done when** tests with a faked `adb` cover fetching, no reports, no device and a refused read; a test drives the dialog with a stand-in source that is not `adb`; the window stays responsive while fetching; the new map entry names its tests.

### 4 — Android file explorer

_Added 2026-12-26 from user feedback and the maintainer's decision._

The user explores the files and folders on an Android device inside zLog, in a **Device Files…** window, and copies the chosen files or folders to the PC with progress and Cancel. By the maintainer's pick the first starting point is an app's folders, private and shared, and that route is built first; then device storage (`/sdcard`) and a path box. Nothing on the device is changed. By the maintainer's decision the dialog has no `adb` built into it: listing and copying stay behind the `adb` module, so iPhone files can use the same window. This step is Android only; step 12 adds iPhones.

Not designed yet. The design settles, for the maintainer to approve:

- whether private app storage can be listed and copied through `run-as` (normally debuggable builds only; not tried on a device);
- a refused folder is shown as refused, never as empty, and what happens when only part of a folder is refused;
- names Windows rejects, names that try to leave the chosen folder, and clashes with files already on the PC;
- file contents are copied as raw bytes (the existing `adb` helpers read text);
- listing and copying run off the UI thread (today's one-off `adb` calls run on it), and closing the window or zLog mid-copy stops the copy;
- how an app is chosen: `src/zlog/adb/packages.py` lists third-party apps only.

Ask the maintainer at the design stop: which files users meant, and from debug or release builds; and whether a copied log should open in zLog.

Not in this step: upload, delete, rename, edit, preview, sync, root.

Behaviour map: a new entry for browsing device files and one for copying them to the PC; SO-04 for offering Get adb… when `adb` is missing; ST-09 for the new menu action in the command palette.

**Files:** `src/zlog/adb/device_files.py` (new), `src/zlog/ui/file_explorer.py` (new), `src/zlog/ui/menus.py`, `src/zlog/ui/main_window.py`, `tests/test_adb_device_files.py` (new), `tests/test_file_explorer.py` (new), `docs/BEHAVIOUR.md`, `docs/GUIDE.md`, `src/zlog/core/device_files.py` (new), possibly `src/zlog/adb/packages.py`, `tests/test_main_window_dbwin.py`.
**Interfaces:** produces `DeviceFileSource` in `src/zlog/core/device_files.py`, the type the window takes, and in the same file `safe_target(folder, name)`, which turns a device file name into a path inside the chosen PC folder or refuses it, both for step 12.
**Needs** 1.
**Escalate:** it runs `adb` commands and writes files named by the device.
**Gate:** the maintainer approves the design at the design stop.
**Done when** tests with a faked `adb` cover listing and opening folders from an app and from `/sdcard`, a typed path, copying a file and a whole folder byte for byte, a refused folder, a partly refused folder, cancelling and closing mid-copy, a name clash on the PC, a name Windows rejects, no device and a device file name that tries to leave the chosen PC folder; a test drives the dialog with a stand-in source that is not `adb`; the action is disabled when This PC is selected; the window stays responsive while listing and copying; the new map entries name their tests.

### 5 — iPhone section in the guide

_Added 2026-12-26 from user suggestions; rewritten when iOS support joined 1.5.0._

An "iPhone" section in `docs/GUIDE.md` covers logs, crash reports and app files. All iPhone guide text goes here, so steps 8 to 12 leave the guide alone. It says:

- **What is needed:** Windows, a USB cable, Apple's device service, **Trust** on the phone, and **File → Set up iPhone…**. It names the Apple installer that step 6 found to work.
- **The limits:** logs start at Start, with no earlier lines. iOS hides private values. Crash traces are not symbolicated. Wi-Fi, the merged view and `--tail` do not cover iPhones. Any feature step 6 found not to work is named.
- **What was tried:** the iPhone model and iOS version from step 6.

It credits go-ios and its licence with a link. `README.md` gets one line in its list of sources.

**Files:** `docs/GUIDE.md`, `README.md`.
**Needs** 10, 11, 12.
**Done when** the guide has the section with the needs, the limits, the tried phone and the credit; `README.md` lists iPhone as a source; no file under `src/` or `tests/` changes.

### 6 — Try go-ios on a real iPhone

_Added 2026-12-26 from the maintainer's decision._

Nobody has run go-ios against an iPhone for this project. Its source suggests logs, crash reports and files need no tunnel, but its README asks for a tunnel and `wintun.dll` on iOS 17 and later. This step settles that before any code relies on it. https://github.com/libimobiledevice/libimobiledevice is a reference for how the phone's services behave, not a second tool.

The session picks the newest go-ios release and checks each command below against that version's `ios --help`. The maintainer runs them on Windows, without admin rights and with no tunnel, on an iPhone with iOS 17 or later:

1. `ios list --details`, before and after tapping **Trust**.
2. `ios syslog --parse` and `ios ostrace` (without `--follow`), one minute each, then unplugging the phone while each runs.
3. `ios crash ls`, and `ios crash cp` for one report into an empty folder.
4. `ios apps` and `ios apps --filesharing`; then with `ios fsync --app=<bundle id>`, list an app's files and pull one. Repeat with an app installed from Xcode that does not share files, if there is one.

The session records in `tests/samples/ios/README.md`:

- the go-ios version, its Windows download URL, the zip's SHA-256 and its licence;
- the iPhone model, the iOS version, which Apple installer was present, and whether `127.0.0.1:27015` accepted a connection;
- for each command: worked, failed or asked for a tunnel, and whether errors went to stdout or stderr;
- for each log command: what it does when the phone is unplugged (exits and with what message, hangs, or reconnects);
- for logs: whether each line has a level, a process name, a pid, a subsystem and fractions of a second;
- whether the crash reports were still on the phone afterwards;
- whether `fsync` can list one folder, or only the whole tree, and how an Xcode-installed app is told apart in the app list;
- which log command D1 selects.

The repo is public, so the phone's name, UDID, serial number, account names, addresses and private message text are replaced with made-up values.

Behaviour map: none; nothing zLog does changes.

**Files:** `tests/samples/ios/README.md` (new), `tests/samples/ios/list.txt` (new), `tests/samples/ios/log.txt` (new), `tests/samples/ios/crash_list.txt` (new), `tests/samples/ios/report.ips` (new), `tests/samples/ios/apps.txt` (new), `tests/samples/ios/files.txt` (new).
**Interfaces:** produces the version, URL and SHA-256 for step 8, and the samples for steps 9 to 12.
**Needs** nothing.
**Gate:** the maintainer says which iPhone the commands will run on. Cleared 2026-12-26 21:25: yes, they have an iPhone with iOS 17 or later.
**Done when** the README holds every item above; each command that worked has its sample; the maintainer has read the redacted samples before they are committed. If logs need a tunnel or admin rights, steps 8 to 12 stop and the maintainer decides again. If only crash reports or only files need one, 1.5.0 ships without that feature: its step (11 or 12) is dropped and step 2's and step 5's Needs lines say so.

### 7 — Fix: logs without a thread ID reopen unparsed

_Added 2026-12-26; found while planning iPhone support, present in v1.4.0._

A row from This PC or Launch App has no thread ID. `format_entry` in `src/zlog/core/session.py` writes the gap as two spaces, and the threadtime pattern in `src/zlog/core/parser.py` needs a number there. On reopening, the whole line lands in the message, and time, level and tag are gone. Session bundles use the same text.

Write `0` for a missing pid or thread ID. Files already saved with the gap must also reopen with their fields: accept exactly that shape (time, pid, two spaces, level, tag). The saved format stays threadtime text. Other sources and custom log formats are not part of this fix.

Behaviour map: ST-04 (X), ST-05 (X), PA-01 (W CLI X).

**Files:** `src/zlog/core/session.py`, `src/zlog/core/parser.py`, `tests/test_session.py`, `tests/test_parser.py`, `tests/test_bundle.py`, `docs/BEHAVIOUR.md`.
**Needs** 1.
**Escalate:** it touches the saved session text.
**Done when** a regression test saves and reopens a row with no thread ID, fails on the old code, and passes with time, pid, level, tag and message kept; the same holds through a session bundle; a line saved by v1.4.0 with the gap reopens with its fields; existing parser tests pass unchanged; ST-04 names the test; **Escapes** has a line for v1.4.0.

### 8 — Get go-ios on demand

_Added 2026-12-26 from the maintainer's decision._

zLog downloads go-ios when the user asks, checks it against a pinned hash and unpacks it into its app-data folder, as it does for `adb`. Nothing from Apple is downloaded or shipped, and the release zip does not contain go-ios.

**File → Set up iPhone…** opens a dialog with two lines, each showing ready or missing:

- **go-ios**, with a **Download** button, which shows progress and can be cancelled. The dialog names go-ios and its licence before the button.
- **Apple's device service**, ready when `127.0.0.1:27015` accepts a connection. When missing, a link opens Apple's download page for the installer step 6 found to work.

The check runs off the UI thread. Settings → Capture gets an **iPhone tool folder** field with Browse, saved as `ios_tool_dir`, default empty. iPhone support is Windows only: on another OS the menu action and the field are hidden.

To build on: `src/zlog/core/adbfetch.py` (pinned URL and hash), and `AdbFetcher` in `src/zlog/ui/adb_fetcher.py` (download, verify, safe unpack). `AdbFetcher` returns the `adb` path and has "adb" in its messages, so it needs the program's name and path passed in. Pin the versioned release URL, never a "latest" one: the hash would stop matching at the next release. `_settings_specs` in `main_window.py` asserts that it matches `DEFAULTS`, so the setting goes in both.

Behaviour map: a new SO entry for getting go-ios (W); SO-04 and ST-03 must still hold.

**Files:** `src/zlog/core/iostool.py` (new), `src/zlog/ui/ios_setup_dialog.py` (new), `src/zlog/ui/adb_fetcher.py`, `src/zlog/ui/adb_setup_flow.py`, `src/zlog/ui/settings_dialog.py`, `src/zlog/ui/menus.py`, `src/zlog/ui/main_window.py`, `src/zlog/core/settings.py`, `tests/test_iostool.py` (new), `tests/test_ios_setup_dialog.py` (new), `tests/test_adb_fetcher.py`, `tests/test_settings.py`, `tests/test_settings_dialog.py`, `docs/BEHAVIOUR.md`.
**Interfaces:** consumes the version, URL and SHA-256 from step 6; produces `resolve_ios_tool(setting, managed) -> (folder, source)` in `zlog.core.iostool`, with source `"setting"`, `"managed"` or `"none"` and an empty folder for `"none"`, and the setting `ios_tool_dir`, for step 10.
**Needs** 1, 3, 4, 6.
**Escalate:** it downloads a program that zLog later runs, and adds a saved setting.
**Done when** tests cover a good download, a wrong hash that installs nothing, a zip entry that points outside the folder, a cancel, and both dialog lines ready and missing; the settings folder wins over the downloaded copy; settings from v1.4.0 load with `ios_tool_dir` empty; the `adb` download tests still pass; a test pins R4: launching zLog without go-ios shows no prompt and starts no go-ios process; the new map entry names its tests.

### 9 — iPhone log reader

_Added 2026-12-26 from the maintainer's decision._

A new source package, `src/zlog/ios/`, beside `adb`, `winlog` and `net`. One module, `src/zlog/ios/tool.py`, is the only place that knows go-ios's arguments and output; everything else calls its functions. A reader thread turns the output of the D1 command into `LogEntry` batches. Parsing is pure and lives in `core`. Nothing in the UI uses it yet.

Rows follow D4 to D7, with thread ID `0` when the phone gives none. A line that cannot be parsed is kept whole as the message (PA-02).

The only go-ios commands `tool.py` may run, all read-only: `list --details`, `syslog --parse` or `ostrace` (never with `--follow`, which would hide a drop), `crash ls`, `crash cp`, `apps`, and listing and pulling with `fsync`.

Facts for the design:

- `AdbReader` in `src/zlog/adb/reader.py` is the model: batching, `_running` set in the constructor, `stream_ended` only when `stop()` was not called.
- `AdbReader` merges stderr into stdout. Here they stay apart, or go-ios's own messages become log rows. stderr must still be drained, or a full pipe stalls the stream.
- A phone that is unplugged ends in `stream_ended`, never in `error`, even though go-ios reports it as an error message (step 6 records it). In `main_window.py` the `error` path stops the capture and rechecks `adb`, so the tab would not wait for the phone. `error` is for other failures, and step 10 must keep it off the `adb` recheck.
- No `Popen` or `run` call in `src/` hides its console window. The go-ios calls do so on Windows.

Behaviour map: a new PA entry for iOS lines (W) and a new SO entry for the iPhone stream (W).

**Files:** `src/zlog/ios/__init__.py` (new), `src/zlog/ios/tool.py` (new), `src/zlog/ios/reader.py` (new), `src/zlog/core/ioslog.py` (new), `src/zlog/core/devices.py`, `tests/test_ioslog.py` (new), `tests/test_ios_tool.py` (new), `tests/test_ios_reader.py` (new), `tests/test_devices.py`, `docs/BEHAVIOUR.md`.
**Interfaces:** consumes the log samples from step 6; produces, for steps 10 to 12: `is_ios_source(serial)` in `zlog.core.devices`, true for a serial that starts with `ios:`; `log_command(tool_dir, serial) -> list[str]` in `zlog.ios.tool`, which removes the prefix; `parse_ios_line(line) -> (LogEntry, process name)` in `zlog.core.ioslog`; and `IosLogReader(serial, tool_dir)` in `zlog.ios.reader`, with a `serial` attribute, `stop()` and the signals `batch_ready(list)`, `error(str)`, `stream_ended()` and `process_names(dict)`, a pid-to-name map sent before the batch that uses it.
**Needs** 6, 7, 8.
**Escalate:** a reader thread and its shutdown; it runs a command.
**Done when** tests parse the step 6 samples into the expected time, pid, level, tag and message; a level outside D4 and an unparsable line are covered; a test with a faked process covers a stream, a stop before the thread starts, a stop mid-stream, a phone that drops (ends in `stream_ended`, not `error`), a missing program and another stderr failure that reaches `error` and no row; a test pins R2: a saved iPhone row reopens with its time, pid, level, tag and message; a test pins R5: `zlog.ios.tool` refuses any command not listed above; `core/ioslog.py` imports no Qt; the new map entries name their tests.

### 10 — iPhones in the device picker

_Added 2026-12-26 from the maintainer's decision._

Refresh also lists iPhones. One is chosen and started like an Android device, and its log fills the active tab.

- **In the picker:** the phone's name, with "(iPhone)" after it. A phone that has not been trusted shows "(tap Trust on the iPhone)" and cannot be started. iPhones sort after Android devices and before This PC. The tab label uses the phone's name and never shows `ios:` or the UDID.
- **On Start:** lines arrive from that moment. "Start from" and the log buffers do nothing for an iPhone. Process names left in the tab by an earlier device are cleared. `proc:` and the App box work from the names the reader sends.
- **When it drops:** the tab waits and resumes with new lines. Lines from the gap are lost, and the status bar says "iPhone back. Lines logged while it was away are missing."
- **Greyed out with an iPhone selected or streaming:** Clear device and its View menu twin, Wi-Fi…, Capture dumpsys, and the crash report and file explorer actions of steps 3 and 4 until steps 11 and 12 enable them.
- **Merged view:** Android devices only. With fewer than two, today's message stays.
- **Without `adb`:** while an iPhone is listed, the empty view gives the normal "pick a device" text, not "adb not found."

Places in `src/zlog/ui/main_window.py` that assume a non-local device is `adb`: `refresh_devices`, `_populate_devices`, `_on_device_list_failed`, `_update_adb_only_controls`, `_capture_dumpsys`, `_clear_device_buffer`, `start`, `start_merged`, `_refresh_process_map`, `_device_abi_for_native`, `_try_reconnect`.

View → Clear device log buffer (`src/zlog/ui/menus.py`) is never greyed out, so with This PC selected it already reaches `adb`; fix that in the same edit.

Three traps:

- `adb devices` runs on the UI thread, at launch too. The iPhone listing must not. Give it a 5-second limit and never run two at once.
- `DeviceController.set_devices` treats any serial missing from the previous call as newly plugged in, and selects it. If Refresh fills the picker with `adb` devices first and adds iPhones later, the iPhone takes the selection on every Refresh.
- `_populate_devices` remembers whatever it selects, so an `adb`-only first fill overwrites a remembered iPhone before the iPhone list arrives (SO-02).

The listing and its thread go in their own module; the window only wires them.

Behaviour map: a new SO entry for iPhones in the picker (W); SO-02, SO-03, SO-04, SO-12, FI-09 and VI-09 (all W) are extended or must still hold.

**Files:** `src/zlog/ios/tool.py` (new), `src/zlog/ui/ios_devices.py` (new), `src/zlog/core/devices.py`, `src/zlog/ui/device_controller.py`, `src/zlog/ui/main_window.py`, `src/zlog/ui/menus.py`, `src/zlog/ui/empty_state.py`, `.claude/skills/run-zlog/scripts/driver.py`, `tests/test_ios_tool.py` (new), `tests/test_main_window_ios.py` (new), `tests/test_devices.py`, `tests/test_device_controller.py`, `tests/test_empty_state.py`, `docs/BEHAVIOUR.md`.
**Interfaces:** consumes `resolve_ios_tool` and `ios_tool_dir` from step 8, `is_ios_source` and `IosLogReader` from step 9, and `list.txt` from step 6; produces `list_ios_devices(tool_dir) -> list[Device]` in `zlog.ios.tool`, whose serials are `ios:<udid>`, and a `name` field on `Device`, default empty, for steps 11 and 12.
**Needs** 3, 4, 8, 9.
**Escalate:** a worker thread and its shutdown; it runs a command.
**Done when** tests with a faked go-ios cover a ready phone, an untrusted one, none, a failing listing and a phone that drops and comes back; a test pins R1: with an iPhone selected or streaming, each function listed above and the View menu action run no `adb` command with its serial; a test pins R3: a go-ios that never answers leaves launch, Refresh and reconnect responsive, and closing the window ends it; a test pins R4: without go-ios no process starts and the picker behaves as before, and a second Refresh with the same phones keeps the user's choice; a remembered iPhone is selected again at launch; `proc:` narrows an iPhone log; a new driver screenshot `iphone-streaming` reads correctly in Light and Dark; the map entries name their tests; the maintainer has streamed from a real iPhone.

### 11 — iPhone crash reports

_Added 2026-12-26 from the maintainer's decision._

With an iPhone selected, step 3's crash reports dialog lists and opens the phone's saved reports. The dialog changes only where it wrongly assumes Android.

Reports are `.ips` files, which on recent iOS are JSON and hard to read raw. The design settles, for the maintainer to approve, which facts are shown above the raw text (for example app, version, time, reason and the crashed thread) and which report types are listed, since iOS also saves reports that are not crashes. The full raw text can always be read and saved. Symbolication is out of scope.

Reports are copied into a new, empty temporary folder, read from there and deleted from the PC afterwards. The copy never removes a report from the phone, and `crash rm` is never run. If step 6 found that copying removes the report from the phone, that goes to the maintainer at the design stop.

Behaviour map: step 3's crash report entry gains iPhones (W); VI-04 must still hold.

**Files:** `src/zlog/ios/tool.py` (new), `src/zlog/ios/crash_reports.py` (new), `src/zlog/core/ips_report.py` (new), `src/zlog/ui/crash_reports_dialog.py` (new), `src/zlog/ui/main_window.py`, `tests/test_ios_crash_reports.py` (new), `tests/test_ips_report.py` (new), `tests/test_crash_reports_dialog.py` (new), `tests/test_main_window_ios.py` (new), `docs/BEHAVIOUR.md`, possibly `src/zlog/core/crash_reports.py`.
**Interfaces:** consumes `CrashReportSource` from step 3, `is_ios_source` from step 9, and `crash_list.txt` and `report.ips` from step 6; produces `copy_crash_reports(tool_dir, serial, folder)` in `zlog.ios.tool`.
**Needs** 3, 10.
**Escalate:** it runs a command and reads files named by the device.
**Gate:** the maintainer approves the design at the design stop.
**Done when** tests with a faked go-ios cover listing, opening, no reports, an untrusted phone, a phone unplugged midway and a report that is not valid JSON, which is shown raw; an Android device still uses the `adb` source; a test pins R5: a report name that points outside the temporary folder is refused, and no command that deletes is run; a test pins R3: the window stays responsive while go-ios is slow; the map entry names the tests; the maintainer has opened a report from a real iPhone.

### 12 — iPhone app files

_Added 2026-12-26 from the maintainer's decision._

With an iPhone selected, step 4's **Device Files…** window starts at the list of apps that share files, plus apps installed from Xcode even if they do not. Opening an app shows its files, and chosen files or folders are copied to the PC.

What iOS allows: an app signed with a developer profile opens its whole folder; any other app shows only Documents, and only if it shares files. An app iOS refuses shows "iOS does not let zLog read this app's files." The window says why other apps are missing: "Only apps that share files, or that you installed from Xcode, are listed."

Facts for the design:

- Step 6 records whether go-ios can list one folder or only the whole tree, and how an Xcode-installed app is told apart. If only the tree, read it once when the app is opened and browse from memory.
- go-ios writes the PC file itself. Copy one file at a time to a path made by `safe_target`, so a device file name never picks the location.
- Only listing and pulling are used, never a command that writes to the phone.
- The photo and media folder is not offered.

Progress, cancelling and name clashes work as step 4 settled them. There is no design gate, as the behaviour is fixed here and by step 4.

Behaviour map: step 4's entries for browsing and copying gain iPhones (W).

**Files:** `src/zlog/ios/tool.py` (new), `src/zlog/ios/device_files.py` (new), `src/zlog/ui/file_explorer.py` (new), `src/zlog/ui/main_window.py`, `tests/test_ios_device_files.py` (new), `tests/test_file_explorer.py` (new), `tests/test_main_window_ios.py` (new), `docs/BEHAVIOUR.md`, possibly `src/zlog/core/device_files.py`.
**Interfaces:** consumes `DeviceFileSource` and `safe_target` from step 4, `is_ios_source` from step 9, and `apps.txt` and `files.txt` from step 6; produces `list_apps(tool_dir, serial)`, `list_app_files(tool_dir, serial, app, folder)` and `copy_app_file(tool_dir, serial, app, path, target)` in `zlog.ios.tool`.
**Needs** 4, 10, 11.
**Escalate:** it runs a command and writes files named by the device.
**Done when** tests with a faked go-ios cover the app list with a sharing app and an Xcode-installed one, no listed apps, opening folders, copying a file and a whole folder, a cancel, a refused app and a phone unplugged midway; an Android device still uses the `adb` source; a test pins R5: a file name with `..`, a drive letter or a character Windows forbids never writes outside the chosen folder, and no command that writes to the phone is run; a test pins R3: the window stays responsive while listing and copying; the map entries name the tests; the maintainer has copied a file from a real iPhone.

### 13 — Fix: a rejected second sender stops the TCP listener

_Added 2026-12-29 from the maintainer's decision; found while diagnosing the listener's reconnect failure._

`NetworkReader` reports a rejected second connection on the same `error` signal as a failed bind. `CaptureController.attach` sends that signal to `MainWindow.on_error`, which calls `_stop_and_recheck_adb()` and so stops the capture: a second program connecting appears to end the first one's stream. This was found by reading the code, not run, so reproduce it at window level first. [network-log-source.md](../archive/network-log-source.md) says the first connection's traffic keeps flowing; `tests/test_net_reader.py` drives the reader without the window and cannot see this. Build on [listener-reconnect.md](listener-reconnect.md), which changes the same accept code and lands first.

Behaviour map: SO-10 (W), SO-12 (W).

**Files:** `src/zlog/net/reader.py`, `src/zlog/ui/main_window.py`, `tests/test_net_reader.py`, `tests/test_network_source.py`, `docs/BEHAVIOUR.md`, possibly `src/zlog/ui/capture_controller.py`.
**Needs** 1.
**Escalate:** it opens a socket.
**Done when** a window-level test connects a second sender while the first is streaming, fails on the old code, and passes with the capture still running, the first sender's later lines shown and the rejection reported to the user; a failed bind still stops the capture and says why; SO-10 names the test.

## Order

6 first, beside 1: they share no file. Then 1. Then 7 and 13, bug fixes. Then 3, then 4. Then 8, then 9, then 10, then 11, then 12, one at a time: they share the menu, the main window and the behaviour map. Then 5, the guide. Then 2, the release, by hand.

## Status

| Step | State |
| --- | --- |
| 1 Header refresh | in progress (2026-12-26 21:19); committed `280d07e` and pushed, waiting for green CI |
| 2 Release 1.5.0 | — |
| 3 Android crash reports | — |
| 4 Android file explorer | — |
| 5 iPhone section in the guide | — |
| 6 Try go-ios on a real iPhone | done (2026-12-26), 704b34c: go-ios 1.3.2 needs no tunnel or admin rights for logs, crash reports or files; D1 is `ostrace`; samples in `tests/samples/ios/`; step 12 must first check that `fsync tree` gives folder paths on Windows |
| 7 Fix: logs without a thread ID reopen unparsed | — |
| 8 Get go-ios on demand | — |
| 9 iPhone log reader | — |
| 10 iPhones in the device picker | — |
| 11 iPhone crash reports | — |
| 12 iPhone app files | — |
| 13 Fix: a rejected second sender stops the TCP listener | — |
