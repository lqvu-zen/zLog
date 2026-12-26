# Plan: Header refresh — one primary action, rare controls out of the way

- **Status:** In progress
- **Tried:** 2026-12-26 designed to the plan's text: `accent` text on `button_pressed` for checked Follow (1.83 Dark, 2.67 Solarized, 3.16 Light) and `accent` = `selection_bg` (3.41 button text in Solarized) fail 4.5:1. Then 2026-12-26 implementer used both fix rounds: 606 passed, 1 failed; the failing test passes with its own file, and the implementer saw it fail the same way on the untouched code in that order (not independently checked).
- **Owner:** Vũ
- **Created:** 2026-12-15
- **Related:** [ui-chrome-refresh.md](../archive/ui-chrome-refresh.md) (the other half of this review); [single-header-bar.md](../archive/single-header-bar.md), [two-bar-header.md](../archive/two-bar-header.md), [toolbar-tidy.md](../archive/toolbar-tidy.md) (earlier passes this builds on); [crash-symbolication.md](../archive/crash-symbolication.md) (the symbol row); the RYOS UI refresh (`lqvu-zen/RYOS` `docs/plans/ui-refresh.md`) whose principles this applies: one filled thing per area, quiet until needed

## Goal

The header shows what you use every minute (device, Start/Stop, app, level, filter) at a glance, with one clearly primary action, and the rarely used symbol controls stop costing a full row.

## Findings
**Screens reviewed:** idle/empty, populated (Light), populated (Dark), filtered, two tabs, details, Settings › Capture · **Screenshots:** `empty.png`, `populated.png`, `dark.png`, `filtered-warn-and-above.png`, `two-tabs.png`, `details.png` in `.claude/skills/run-zlog/screenshots/` (driver run 2026-12-15, offscreen, 1100×700 at the driver's scale)

### High
> Hurts usability or looks broken.

#### H1. Twenty-odd controls of equal weight, and no primary action
- **Screen / location:** header — `src/zlog/ui/build.py:268-301` (`top_row`), styled by `QPushButton { … border: 1px solid muted }` at `src/zlog/ui/theme.py:80`
- **What & why:** Row 1 holds Device, Refresh, Wi-Fi…, Start, Stop, Pause, Clear, Clear device, Follow, to-top, to-latest, App box, Load, Apply, Clear app, Launch App…, Level — every one drawn as the same grey bordered box, separated only by `_vsep()` lines. Nothing says "press this to begin": Start is a 34 px glyph button (`▶`) the same weight as Clear, and the disabled-state grey of Start/Stop/Pause (`populated.png`) reads almost like the enabled boxes beside it. The eye has no entry point, so a returning user hunts for Start and a new user cannot tell the stream controls from the app controls. The heuristics' "the primary action in the current state should read as primary" fails.
- **Recommendation:** Make the stream control the one filled button: a single **Start/Stop** toggle (accent fill, "▶ Start" ⇄ "■ Stop", Pause beside it as a quiet button) replacing the separate Start and Stop glyph buttons. Every other header button becomes **quiet** (flat, no border at rest, the existing `button_hover` fill on hover — the pattern `newTabButton` already uses). Keep `_vsep()` group dividers.
- **Screenshot:** `populated.png`, `empty.png`

#### H2. The symbol row costs a full header row for a rare task
- **Screen / location:** `src/zlog/ui/build.py:305-319` (`symbol_row`), added in [crash-symbolication.md](../archive/crash-symbolication.md)
- **What & why:** Mapping (field + Load… + Clear), Native symbols (field + Load… + Clear) and Symbolicate are always visible, even with no crash in the log. They take ~30 px of height above the log on every launch and add four more equal-weight buttons, two of them both labelled "Clear" (next to row 1's "Clear app", "Clear device" and the ✕ "Clear the log view" — five different Clears in two rows).
- **Recommendation:** Move the symbol controls into a **Symbols** popover/menu button in row 1 (quiet, with a dot when a mapping or symbols folder is loaded, and the Symbolicate toggle inside), or into the detail pane's header where crash traces are read. The row goes. Rename the two Clears inside it "Remove mapping" / "Remove symbols".
- **Screenshot:** `populated.png`

### Medium
> Noticeable friction or inconsistency.

#### M1. The App group is four buttons for one filter
- **Screen / location:** `src/zlog/ui/build.py:290-295` (`package_box`, `load_pkgs_btn`, `apply_pkg_btn`, `clear_pkg_btn`, `launch_app_btn`)
- **What & why:** An editable combo plus Load, Apply and Clear app is the shape of a form, not a filter: Apply is a step a combo could do on selection/Enter, and Clear app duplicates clearing the combo. Launch App… is a different job (start a program) sitting in the filter group.
- **Recommendation:** App combo applies on selection and on Enter; Load becomes the combo's own refresh item ("Load running apps…") or a small ↻ inside the group; Clear app becomes the combo's clear button (`QLineEdit.setClearButtonEnabled` on its line edit). Launch App… moves next to Start/Stop (it starts a source) or into File, where Follow File… already lives.

#### M2. Follow is a checkbox among buttons
- **Screen / location:** `src/zlog/ui/build.py:138` (`follow_check`), placed at `:283`
- **What & why:** A checkbox in a strip of buttons reads as a different kind of control, and its filled-blue checked indicator (`theme.py` `QCheckBox::indicator:checked`) is the most saturated thing in the header — louder than Start.
- **Recommendation:** A checkable quiet tool button ("Follow", pressed state = accent text + `button_pressed` fill) grouped with to-top/to-latest, which are the same concern (scroll position).

#### M3. Match navigation is two bare "<" ">" buttons
- **Screen / location:** `src/zlog/ui/build.py:173-176` (`match_prev_btn`, `match_next_btn`), in `filter_row` `:322-328`
- **What & why:** "<" and ">" with no label sit after the filter box and read as history or pagination; the count label beside them is empty until a search runs.
- **Recommendation:** Move them **inside** the filter box's right edge as quiet chevrons with the count ("3 / 41"), shown only when the free-text part matches; tooltips keep F3 / Shift+F3.

### Low
> Polish.

#### L1. "Settings…" is a top-level menu-bar action
- **Screen / location:** `src/zlog/ui/menus.py:266`
- **What & why:** A menu-bar item that opens a dialog instead of a menu surprises keyboard users (Alt+S opens a window, not a menu) and looks like a menu title with a stray ellipsis.
- **Recommendation:** Move it to File › Settings… (Ctrl+,), keep the shortcut.

#### L2. Header buttons are text and glyph mixed without a rule
- **Screen / location:** `src/zlog/ui/build.py:255-266` (glyph buttons) vs text buttons elsewhere
- **What & why:** Refresh, Start, Stop, Clear, to-top, to-latest are Unicode glyphs (`↻ ▶ ■ ✕ ⤒ ⤓`) whose rendering depends on the font; Wi-Fi…, Pause, Load are words.
- **Recommendation:** Draw the glyph buttons from a small SVG icon set tinted with theme tokens (Lucide or Fluent System Icons, as RYOS does in `ryos/qtui/icons.py`), so they render the same in every font and scale; keep words for actions that have no universal icon.

### What already works well
- The **log view** itself: one dense line per entry, coloured level chips that carry a letter (not colour alone), per-level text colour, the heat scrollbar's error ticks. Don't touch the delegate or the model.
- The **filter box** as a full-width row with a precise placeholder (`level:E tag:Activity package:com.x -noise text`) — it is the right hero; this plan only moves things around it.
- **Tabs** flattened to an underline style (`theme.py` `QTabBar` rules) — clean; keep.
- `_vsep()` grouping and the tooltips on every glyph button.

### Deferred
- Merging the device combo and the App combo into one "source" picker — needs its own design pass (devices, This PC, files, Docker, network sources all land there). Candidate Draft plan.
- A command palette entry point in the header — [command-palette.md](../archive/command-palette.md) exists; out of scope here.

## Scope

- **In:** H1, H2, M1, M2, M3, L1, L2.
- **Out (non-goals):** theme colours, borders, docks, detail pane, status bar, empty state (all in [ui-chrome-refresh.md](../archive/ui-chrome-refresh.md)); new features; keyboard shortcuts other than Ctrl+, for Settings.

## Design

| File | Layer | Change |
|---|---|---|
| `src/zlog/ui/build.py` | ui | Replace `start_btn`/`stop_btn` with one `stream_btn` (object name `primaryButton`, checkable-free: text and slot swap with state); `follow_check` → checkable `QToolButton` `follow_btn`; drop `symbol_row` and build a `symbols_btn` (`QToolButton`, `InstantPopup`, a small `QWidget` popup or `QMenu` with `QWidgetAction`s holding the existing mapping/symbols edits, load/remove buttons and the Symbolicate toggle); App group per M1; match nav inside the query box (`QLineEdit.addAction` for the chevrons, count via a trailing `QLabel` or the placeholder-free right margin) |
| `src/zlog/ui/symbols_popup.py` (new) | ui | The Symbols popup as its own module, per the architecture rule; takes the widgets/callables it needs, never imports `main_window` |
| `src/zlog/ui/main_window.py` | ui | Thin slot changes only: `_on_stream_clicked` dispatches to the existing start/stop paths; every `pause_btn.setText` site keeps working; the state that enabled/disabled `start_btn`/`stop_btn` now sets `stream_btn`'s text/enabled. No new logic over ~30 lines here |
| `src/zlog/ui/menus.py` | ui | Settings… into File with Ctrl+,; remove the top-level action |
| `src/zlog/ui/icons.py` (new) | ui | SVG icon set + `icon(name, color, size)` (tinted from theme tokens), used by the glyph buttons |
| `src/zlog/core/theme.py` | core | New tokens: `accent` (primary fill), `accent_text` (text on it), `accent_hover` — defined for every built-in theme; a custom theme without them falls back to `selection_bg` / `selection_text` |
| `src/zlog/ui/theme.py` | ui | `build_stylesheet`: `QPushButton#primaryButton` filled with `accent`; quiet rule for header `QPushButton`/`QToolButton` (transparent, no border at rest, `button_hover` on hover, `button_pressed` + `accent` text when checked) — scoped to the header container's object name so dialogs keep bordered buttons |
| `.claude/skills/run-zlog/scripts/driver.py` | test tooling | Scenarios `header-idle`, `header-streaming`, `symbols-popup` |
| `tests/` | test | See Verification |

## Architecture touch points

- **Threading:** none new. Start/Stop still go through the existing capture paths (`CaptureController`); the toggle only changes which slot a click calls.
- **Model/proxy:** untouched.
- **Dependency direction:** `icons.py` and `symbols_popup.py` are `ui`; new theme tokens live in `core/theme.py` (Qt-free) as the others do.
- **main_window size:** the Symbols popup and icons are separate modules so `main_window.py` only wires them.

## Risks & regressions to check

- Start/stop streaming, autoscroll-at-bottom, clear, filtering while data flows — with the toggle, in every source type (device, This PC, file follow, Docker, network).
- Pause/Resume still swaps text at every `pause_btn.setText` site (`main_window.py:3481, 3808, 3819, 4004`).
- Disabled states: the toggle with no device selected, with adb missing ("This PC" still startable — [usable-without-adb.md](../archive/usable-without-adb.md)).
- Symbolication still applies to crash traces with the row gone; loading, removing and the Symbolicate toggle behave as they did from the row, and the saved `mapping_path` (`core/settings.py:60`) still loads at launch.
- Custom themes saved before this change load without the new tokens (fallback).
- Window minimum width: the header must still fit at the size [toolbar-tidy.md](../archive/toolbar-tidy.md) settled on.

## Verification

- [ ] `uv run pytest`
- [ ] `uv run ruff check .` and `uv run ruff format --check .`
- [ ] `run-zlog` before/after: `smoke`, `empty`, `populated`, `dark`, `two-tabs`, plus new `header-idle`, `header-streaming`, `symbols-popup` — read every screenshot, Light and Dark
- [ ] Test: clicking the stream button starts then stops a fake source; its text and enabled state follow capture state
- [ ] Test: a custom theme JSON without `accent*` loads and renders the primary button with the fallback
- [ ] Test: Symbols popup — load/remove mapping and symbols, toggle Symbolicate, state indicator on the button
- [ ] Test: App combo applies on selection and Enter; clear button clears the package filter
- [ ] Test: F3/Shift+F3 still step matches; chevrons hidden with no free-text query

## Open questions

None. Settled on 2026-12-25 by the maintainer's "go as your recommendations":

- Symbols controls go in a header popover.
- Launch App… moves next to Start (the plan named no recommendation; the project manager's pick).
- A new `accent` token per theme, defaulting to `selection_bg`.

Settled on 2026-12-26 by the maintainer ("approved, implement it with all seven recommendations"), overriding M2 and the Design table where they differ:

- Checked Follow is normal text with a 2px `accent` underline and no fill.
- Solarized Dark's `accent` is `#1f76b4`, not its `selection_bg`.
- Match chevrons show whenever there is free text, with "0 matches".
- Deleting the App text by hand clears the filter at once.
- Symbols commands in menus or Ctrl+K are a separate change.
- English, 100-200% scaling, desktop viewing distance.
- This change also updates `docs/DESIGN.md` and `README.md`.
