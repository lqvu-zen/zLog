# zLog v1.5.0: header refresh

_Created 2026-12-26 by the project manager from the maintainer's decisions. Replaces nothing. Each code step goes through the devflow agent team via its skill._

## Goals

1. The header shows what is used every minute, with one clearly primary action, and the rare symbol controls stop costing a row.
2. Ship **1.5.0** by hand as **Release** says, when the maintainer says the app is good enough.

## Who does what

| Step | Who | How |
|---|---|---|
| 1 Header refresh | coding session | `/devflow:add-feature` |
| 2 Release 1.5.0 | maintainer | by hand; the maintainer names the version |

## Steps

### 1 — Header refresh

_Added 2026-12-26 from the maintainer's decision._

Finish [ui-header-refresh.md](ui-header-refresh.md), which holds the findings and the design approved on 2026-12-25 and 2026-12-26. Where its "Open questions" section differs from its M2 or Design table, that section wins. The code is partly written and uncommitted in the working tree: build on it, never revert it. Set that plan's status to Done when this step lands, and archive it as `docs/plans/README.md` says.

Behaviour map: SO-12, FI-09, FI-10, VI-04, VI-05, VI-11, ST-09.

**Files:** `src/zlog/ui/build.py`, `src/zlog/ui/main_window.py`, `src/zlog/ui/menus.py`, `src/zlog/ui/query_line_edit.py`, `src/zlog/ui/theme.py`, `src/zlog/ui/theme_editor.py`, `src/zlog/ui/header_controls.py` (new), `src/zlog/ui/icons.py` (new), `src/zlog/ui/symbols_popup.py` (new), `src/zlog/core/theme.py`, `src/zlog/core/theme_io.py`, `.claude/skills/run-zlog/scripts/driver.py`, `tests/test_header.py` (new), `tests/test_icons.py` (new), `tests/test_match_nav.py` (new), `tests/test_symbols_popup.py` (new), `tests/test_dir_follower.py`, `tests/test_empty_state.py`, `tests/test_file_follower.py`, `tests/test_follow_scroll.py`, `tests/test_main_window_adb.py`, `tests/test_main_window_dbwin.py`, `tests/test_main_window_evtlog.py`, `tests/test_main_window_settings.py`, `tests/test_package_selector.py`, `tests/test_settings_dialog.py`, `tests/test_theme.py`, `tests/test_theme_io.py`, `docs/BEHAVIOUR.md`, `docs/DESIGN.md`, `docs/GUIDE.md`, `README.md`.
**Needs** nothing.
**Done when** the tests the map rows above name pass; the header behaves the same for every source (device, This PC, followed file, Docker, network); the screenshots `header-idle`, `header-streaming` and `symbols-popup` read correctly in Light and Dark; the **Verify** commands and CI are green.

### 2 — Release 1.5.0

_Added 2026-12-26 from the maintainer's decision._

Release by hand as **Release** in `.claude/devflow.md` says, including its Checklist. The human checks still open from the chrome refresh (listed in `docs/STATUS.md`) are done here if not before.

**Files:** `CHANGELOG.md`, `src/zlog/__init__.py`, `pyproject.toml`, `uv.lock`.
**Needs** 1, plus green CI.
**Gate:** the maintainer says the app is good enough to release.
**Done when** v1.5.0 is published with `zlog-v1.5.0-win64.zip` and the Checklist is ticked.

## Order

1, the header refresh. Then 2, the release, by hand.

## Status

| Step | State |
| --- | --- |
| 1 Header refresh | — |
| 2 Release 1.5.0 | — |
