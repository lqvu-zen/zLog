# zLog: devflow profile

The devflow skills and agents read this file for everything specific to this project. Keep the headings exactly as they are: briefs paste these sections by name. Write each section as rules and facts, not history.

## Project

- **What it is:** a Windows-first desktop live log viewer. Android `adb logcat`, Windows debug output and Event Log, a launched app, a Docker container, a TCP listener, followed files and folders all land in one filterable view. Ships as a cx_Freeze Windows zip on GitHub releases. Also has a headless `zlog --tail` mode.
- **Repo:** lqvu-zen/zLog (main branch: `main`)
- **Maintainer:** Vu Le-Quang (lqvu-zen), time zone UTC+7. They decide, name versions and run the manual checks.
- **Languages and stack:** Python 3.14, PySide6 (Qt), pywin32 on Windows, uv, pytest, ruff, cx_Freeze.

## Where things live

| Concern | File |
|---|---|
| Entry points | `src/zlog/app.py`, `src/zlog/__main__.py`, `src/zlog/cli.py` |
| Pure logic (no Qt): parsing, query, export, settings, tabs | `src/zlog/core/` |
| `adb` sources | `src/zlog/adb/` |
| Windows sources (debug output, Event Log, launched app) | `src/zlog/winlog/` |
| TCP listener source | `src/zlog/net/` |
| UI: window, model/proxy, delegate, dialogs | `src/zlog/ui/` |
| Themes | `src/zlog/core/theme.py` (data), `src/zlog/ui/theme.py` (stylesheet) |
| Tests | `tests/` |
| Version | `src/zlog/__init__.py`, `pyproject.toml` |
| Build | `cxfreeze_setup.py`, `build.bat`, `.github/workflows/release.yml` |
| Plans | `docs/plans/`, finished ones in `docs/archive/` (both local only, gitignored: save edits, commit nothing) |
| Full file map | `CLAUDE.md`, "Where things live" |

## Architecture rules

- **Plan first.** No code without an approved plan in `docs/plans/`, one plan per purpose, indexed in `docs/plans/README.md`, its status line kept current (Draft, Approved, In progress, Done). Check for pending plans before new work. Why: scope is agreed before it costs rework.
- **`core/` never imports Qt.** Why: its tests run without a display.
- **Dependencies point one way: `ui` to the sources (`adb`, `winlog`, `net`) to `core`.** Why: the reverse creates import cycles and ties data to widgets.
- **Worker threads never touch widgets.** They emit signals and slots on the main thread update the UI. Why: Qt widgets are not thread-safe.
- **The model stays virtualized.** Append with `append_entries`; never reset the model to add lines and never build a widget per row. Why: captures reach millions of rows.
- **Filter through the proxy, never by dropping rows from the master list.** Why: clearing a filter must be instant.
- **Keep reader batching.** Why: one signal per line floods the event loop.
- **Windows-only imports stay lazy and guarded by `is_supported()`.** Why: `core`, `adb` and `ui` must import on Linux CI.
- **Colors come from a `Theme` token**, never a hex value in a widget. Why: four built-in themes and user themes.
- **A new dialog, menu action or feature flow gets its own `ui/` module.** `main_window.py` holds wiring and thin slots; more than about 30 lines of new logic belongs elsewhere. Why: it has regrown past a split once.
- **Don't touch the version.** It changes only in a `Release X.Y.Z` commit, in both version files, never per change and never with a `-dev` suffix.
- **No code comments** in new or changed code. Names, structure and tests carry the intent; reasons go in docs and the commit message. Existing comments stay unless their line is rewritten. Settles CLAUDE.md: "**Comments explain WHY, not WHAT.**".

## Verify

Run from the repo root. All must pass before a change is reviewed.

```bash
uv run ruff check .
uv run ruff format --check .
uv run python -c "import zlog.ui.main_window"
```

For a change under `src/` or `tests/`, also run the tests of the files touched and their close neighbours, not the whole suite (it takes well over 10 minutes locally; CI runs it on every push):

```bash
uv run pytest tests/test_<area>.py
```

The full suite, `uv run pytest -q`, runs only as a QA pass the maintainer asks for. A trailing Windows "access violation" trace after 100% with exit code 0 is a known Qt shutdown artifact, not a failure.

## Edit bounds

- **The implementer may edit:** `src/zlog/`, `tests/`, `docs/BEHAVIOUR.md`, `docs/GUIDE.md`.
- **Only when the plan names them:** `pyproject.toml`, `uv.lock`, `cxfreeze_setup.py`, `build.bat`, `.github/workflows/`, `CHANGELOG.md`, `.claude/skills/run-zlog/scripts/driver.py`.
- **Never staged:** `build/`, `dist/`, `.venv/`, `__pycache__/`, `.claude/settings.local.json`, `.claude/skills/run-zlog/screenshots/`.

## Escalate

The implementer runs on the board's `implementer.escalate` model for: reader threads and their shutdown, Windows ctypes and pywin32 code, packaging and the release workflow, the saved settings and session formats, anything that runs a command or opens a socket (watch actions, webhook, TCP listener, adb download). A plan step's `**Model:**` line overrides this. (inferred, please check)

## See it working

- Screenshots, off-screen, with sample rows and no device: `uv run --with pillow python .claude/skills/run-zlog/scripts/driver.py <scenario>`; they land in `.claude/skills/run-zlog/screenshots/`. Add a scenario for a new UI state. It runs under Qt's app name `python`, so it does not read zLog's settings.
- Headless help: `uv run python -m zlog --help`.
- Never start the app itself (`uv run zlog`): it cannot be pointed at a scratch folder, so it would use the real data in `%APPDATA%/zlog` and `%LOCALAPPDATA%/zlog`. The maintainer does live and device checks.
- Tests that build a `MainWindow` patch `MainWindow._settings_path` to `tmp_path`.

## Project skills

zLog's own skills in `.claude/skills/` are switched off; their facts are in this profile.

- **Locate:** none
- **Design:** none
- **Implement:** none
- **Review:** `devflow-ui:review-ui`: only when the change alters what a screen looks like.
- **Test:** none
- **Release:** none

## Design system

- **File:** `docs/DESIGN.md`, in Google's DESIGN.md format.
- **Platforms the project ships to:** desktop (Qt Widgets, PySide6), Windows first.
- **UI surfaces:** the main window and its dialogs, `src/zlog/ui/`.

## Release

No release is cut or suggested until the maintainer says the app is good enough.

- **Repo:** `lqvu-zen/zLog`.
- **Version files:** `src/zlog/__init__.py` (`__version__ = "X.Y.Z"`); `pyproject.toml` (`version = "X.Y.Z"`). SemVer; both match.
- **Build:** `uv lock`, then `uv run --extra build python cxfreeze_setup.py build`; output in `build/exe.win-amd64-<pyver>/`.
- **Gate:** CI green on the last commit that changes `src/`, `tests/`, `pyproject.toml`, `uv.lock` or `cxfreeze_setup.py` (`gh run list --branch main`). No local test run stands in for it. Every plan meant for the release is Done.
- **Stamp:** none.
- **Sign:** none.
- **Steps:** add `## [X.Y.Z] — YYYY-MM-DD` and its link to `CHANGELOG.md`; set both version files; `uv lock`; build and start `zlog.exe` (maintainer); commit `Release X.Y.Z`, staging by path; tag `vX.Y.Z` (annotated); push commit and tag. **Pushing the tag publishes**: `.github/workflows/release.yml` builds, zips and creates the GitHub release, and fails if the tag does not match `__version__`.
- **Artifacts:** `zlog-vX.Y.Z-win64.zip`.
- **Notes:** generated by GitHub.
- **After:** mark `docs/plans/release-X.Y.Z.md` Done.

### Lineup

| Artifact | Must contain | Must not contain |
|---|---|---|
| `zlog-vX.Y.Z-win64.zip` | `zlog.exe`, its runtime, `lib/zlog/assets` | settings, logs, `adb` binaries |

### Checklist

- [ ] The downloaded zip unpacks and `zlog.exe` starts.
- [ ] Settings and saved tabs from the previous version still load.
- [ ] A live capture works from a real device and from This PC.

## Try it

- **Unpack:** unzip into a new folder in the scratchpad.
- **Drive:** `zlog.exe --help`; UI checks go through the screenshot driver from source.
- **Throwaway data:** none is possible for the built app; the maintainer starts it.
- **Never:** start the app window; run anything from inside an unpacked folder except the program itself.

## Standing rules

- Few release plans: the current one and the next at most.
- The version number is the maintainer's.
- No release is cut or suggested until the maintainer says so.
- Releases are made by hand as **Release** says; there are no release candidates.
- Targeted tests per change; the full suite is a separate QA pass.
- Stage files by path, never `git add -A`.
- Every escaped bug adds its check.
