# zLog v1.5.0: header refresh, Android crash reports and file explorer

_Created 2026-12-26 by the project manager from the maintainer's decisions. Replaces nothing. Each code step goes through the devflow agent team via its skill._

## Goals

1. The header shows what is used every minute, with one clearly primary action, and the rare symbol controls stop costing a row.
2. An Android app's saved crash reports can be fetched and read in zLog.
3. Files and folders on an Android device can be browsed, and downloaded or copied to the PC.
4. Ship **1.5.0** by hand as **Release** says, when the maintainer says the app is good enough.
5. The guide says how to read iPhone logs with what zLog already has.

## Who does what

| Step | Who | How |
|---|---|---|
| 1 Header refresh | coding session | `/devflow:add-feature` |
| 2 Release 1.5.0 | maintainer | by hand; the maintainer names the version |
| 3 Android crash reports | coding session | `/devflow:add-feature` |
| 4 Android file explorer | coding session | `/devflow:add-feature` |
| 5 iPhone logs in the guide | coding session | `/devflow:add-feature` |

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
**Needs** 1, 3, 4, 5, plus green CI.
**Gate:** the maintainer says the app is good enough to release.
**Done when** v1.5.0 is published with `zlog-v1.5.0-win64.zip` and the Checklist is ticked.

### 3 — Android crash reports

_Added 2026-12-26 from user feedback and the maintainer's decision._

Users want to get an Android app's crash reports through zLog, beyond what scrolls past in the live log. Not designed yet. The design settles, for the maintainer to approve: what counts as a crash report (the crash log buffer, the system's saved reports, tombstones, a bugreport), what is readable on a normal, unrooted device, and how a report is shown and saved. `src/zlog/core/native_trace.py` and `native_symbols.py` already handle native traces, and loaded mappings deobfuscate crash traces (VI-04). Android only: iOS is parked. By the maintainer's decision the dialog has no `adb` built into it: fetching stays behind the `adb` module, so another kind of device could supply reports later.

Behaviour map: a new entry for fetching crash reports; VI-04 for how fetched traces are deobfuscated.

**Files:** `src/zlog/adb/crash_reports.py` (new), `src/zlog/ui/crash_reports_dialog.py` (new), `src/zlog/ui/menus.py`, `src/zlog/ui/main_window.py`, `tests/test_adb_crash_reports.py` (new), `tests/test_crash_reports_dialog.py` (new), `docs/BEHAVIOUR.md`, `docs/GUIDE.md`, possibly `src/zlog/core/crash_reports.py` (new).
**Needs** 1.
**Escalate:** it runs `adb` commands.
**Gate:** the maintainer approves the design at the design stop.
**Done when** tests with a faked `adb` cover fetching, no reports, no device and a refused read; a test drives the dialog with a stand-in source that is not `adb`; the window stays responsive while fetching; the new map entry names its tests.

### 4 — Android file explorer

_Added 2026-12-26 from user feedback and the maintainer's decision._

The user explores the files and folders on an Android device inside zLog, in a **Device Files…** window, and copies the chosen files or folders to the PC with progress and Cancel. By the maintainer's pick the first starting point is an app's folders, private and shared, and that route is built first; then device storage (`/sdcard`) and a path box. Nothing on the device is changed. By the maintainer's decision the dialog has no `adb` built into it: listing and copying stay behind the `adb` module, so iPhone files can use the same window. This step is Android only.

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

**Files:** `src/zlog/adb/device_files.py` (new), `src/zlog/ui/file_explorer.py` (new), `src/zlog/ui/menus.py`, `src/zlog/ui/main_window.py`, `tests/test_adb_device_files.py` (new), `tests/test_file_explorer.py` (new), `docs/BEHAVIOUR.md`, `docs/GUIDE.md`, possibly `src/zlog/core/device_files.py` (new), `src/zlog/adb/packages.py`, `tests/test_main_window_dbwin.py`.
**Needs** 1.
**Escalate:** it runs `adb` commands and writes files named by the device.
**Gate:** the maintainer approves the design at the design stop.
**Done when** tests with a faked `adb` cover listing and opening folders from an app and from `/sdcard`, a typed path, copying a file and a whole folder byte for byte, a refused folder, a partly refused folder, cancelling and closing mid-copy, a name clash on the PC, a name Windows rejects, no device and a device file name that tries to leave the chosen PC folder; a test drives the dialog with a stand-in source that is not `adb`; the action is disabled when This PC is selected; the window stays responsive while listing and copying; the new map entries name their tests.

### 5 — iPhone logs in the guide

_Added 2026-12-26 from user suggestions and the maintainer's decision._

Users suggested iOS support, which stays parked. Until then, an "iPhone logs" section in `docs/GUIDE.md` says how to read an iPhone's syslog by running a third-party tool through **Launch App…**, and to use Apple's own tools for crash logs and app files. No code. The session checks the tool and its command against the tool's current docs (go-ios and pymobiledevice3 both have a syslog command), and `src/zlog/winlog/launcher.py` for what Launch App does with the output.

The section states what the user needs (Apple's device service on the PC, **Trust** on the phone, the tool) and what they don't get: times are arrival times, levels are guessed and the tag is the program's name, so `level:`, `tag:` and app filtering barely work. None of this has been tried on an iPhone, and the section says so until the maintainer reports a try.

**Files:** `docs/GUIDE.md`.
**Needs** 1.
**Done when** the guide has the section with the command, the requirements, the limits and whether it was tried on an iPhone; no file under `src/` or `tests/` changes; no behaviour-map entry is added, as nothing zLog does changes.

## Order

1, the header refresh. Then 3, then 4: they share the menu and the main window, so one at a time. Then 5, the guide section, which edits `docs/GUIDE.md` as 3 and 4 do. Then 2, the release, by hand.

## Status

| Step | State |
| --- | --- |
| 1 Header refresh | stopped (2026-12-26 21:12): `test_typing_in_query_bar_is_debounced` fails when the touched test files share a process; built and uncommitted in the working tree, not reviewed; see Tried |
| 2 Release 1.5.0 | — |
| 3 Android crash reports | — |
| 4 Android file explorer | — |
| 5 iPhone logs in the guide | — |
