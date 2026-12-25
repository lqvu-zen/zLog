# Plan: Chrome refresh — fields you can see, panes that earn their space

- **Status:** stopped (2026-12-25, after re-review): second review still has a blocker: the new behaviour-map row VI-10 and its test claim folding works, but folding a selected trace can crash (access violation, `ui/log_model.py` emits `layoutChanged` without `layoutAboutToBeChanged`, present before this change); all 3 parts and the fix round are built and uncommitted in the working tree, the maintainer's decision and the commit are left; see Tried. Maintainer's decisions: the pane expands on mouse release; on a fold header row it also waits the double-click time.
- **Tried:** expanding the detail pane synchronously in the `selectionChanged` slot, as the design says (part 2): the table shrinks while the mouse button is still down, so a 1 px move selects rows 396-399 instead of row 396 (reproduced offscreen, 400 rows); expanding on mouse release (`ui/press_gate.py`): fixes the drag selection, but the release still comes before a double-click's second press (review, offscreen); waiting the double-click time on fold headers: folding now works there, but its test stands in for `toggle_fold` because the real fold can crash the process (5 of 6 offscreen runs in the re-review).
- **Owner:** Vũ
- **Created:** 2026-12-15
- **Related:** [ui-header-refresh.md](ui-header-refresh.md) (the other half of this review); [theming-dark-mode.md](theming-dark-mode.md), [saved-filters-width.md](saved-filters-width.md), [remember-splitter.md](remember-splitter.md), [empty-state-and-polish.md](empty-state-and-polish.md), [usable-without-adb.md](usable-without-adb.md), [bundle-adb.md](bundle-adb.md); the RYOS UI refresh (`lqvu-zen/RYOS` `docs/plans/ui-refresh.md`), which also moves to Fusion and 6 px corners

## Goal

In every theme the filter box and other fields are visibly fields, the log gets the window's height until you ask for details, and a missing adb or an empty preset list tells you what to do instead of showing blank space.

## Findings
**Screens reviewed:** idle/empty, populated (Light), populated (Dark), details · **Screenshots:** `empty.png`, `populated.png`, `dark.png`, `details.png` in `.claude/skills/run-zlog/screenshots/` (driver run 2026-12-15, offscreen)

### High
> Hurts usability or looks broken.

#### H1. In Dark, text fields have no visible edge — the filter box disappears
- **Screen / location:** every `QLineEdit`/`QComboBox` — `src/zlog/ui/theme.py:64` (`QLineEdit, QComboBox { background-color: base; color: text; }`, no border); tokens `window #1e1e1e`, `base #252526` in `src/zlog/core/theme.py:69-71`
- **What & why:** Setting a background on a line edit drops the native frame, so in Dark the field is `#252526` on `#1e1e1e` — about 1.1:1, far below the 3:1 a control's boundary needs (WCAG 1.4.11). In `dark.png` the full-width filter box, the app's most important control, is only findable by its placeholder text; the Mapping and Native symbols fields look like labels. Light survives only because `#ffffff` on `#f3f3f3` is faintly visible.
- **Recommendation:** Give fields a 1 px border from a new `field_border` token held to ≥ 3:1 against `window` in every built-in theme, a 2 px `accent` (or `selection_bg`) border on `:focus`, and the same for `QComboBox`, `QSpinBox`, `QPlainTextEdit` (the detail pane). Add a small Qt-free contrast check (WCAG ratio) in `core/` so the built-in themes are tested and the theme editor can warn when a custom `field_border` falls under 3:1 (zLog has no contrast check today).
- **Screenshot:** `dark.png`

### Medium
> Noticeable friction or inconsistency.

#### M1. The Saved Filters dock is open by default, empty, and too narrow for its own title
- **Screen / location:** `src/zlog/ui/build.py:356-367` (panel label `"Saved Filters"` at `:359`, dock title at `:364`)
- **What & why:** On first launch a 80 px column shows a dock title elided to "Save…", float/close buttons, the words "Saved Filters" again, and an empty list with no hint — 80 px of the log's width for nothing. A new user can't tell what it is or how to fill it.
- **Recommendation:** Drop the duplicate in-panel label; set a minimum dock width that fits "Saved Filters" plus its buttons; when the list is empty show a two-line hint in it ("No saved filters yet. Type a filter, then Save filter…"); and start the dock hidden until the first filter is saved (View › Saved Filters still opens it; the user's own open/closed choice keeps winning once made).
- **Screenshot:** `empty.png`, `populated.png`

#### M2. The detail pane takes a quarter of the height before anything is selected
- **Screen / location:** `src/zlog/ui/build.py:251` (`_splitter.setSizes([520, 150])`), placeholder at `:119`; state restored by `main_window.py:3082-3085`
- **What & why:** Until a line is selected, ~150 px under the log hold only "Select a line to see its full message here." (`empty.png`, `populated.png`) — the log, the star of the window, loses ~25% of its height on every first launch and in every new window.
- **Recommendation:** First-run default collapsed to a slim header bar ("Details — select a line"), expanding to the remembered height on the first selection or Enter; keep restoring a user-set height from `splitter_state` exactly as today.

#### M3. Missing adb: the empty state and the status bar disagree, and neither offers the fix
- **Screen / location:** empty state `src/zlog/ui/main_window.py:2306-2316` (`_update_placeholder`); status text `:681`, `:710`
- **What & why:** With no adb the centre says "pick a device and press Start", while the status bar says "adb not found — install Android platform-tools and add it to PATH." in plain text with no action. The app *can* fetch adb ([bundle-adb.md](bundle-adb.md)) and *can* capture This PC without it ([usable-without-adb.md](usable-without-adb.md)), but the empty state offers neither.
- **Recommendation:** A third empty-state branch when adb is missing: "adb not found. **Get adb…** · **Capture this PC** · **Open a log…**", the links calling the existing `adb_setup_flow`, selecting This PC, and File › Open. The status bar keeps a short "adb not found" with the same Get adb… as a clickable label.
- **Screenshot:** `empty.png`

#### M4. The stylesheet draws over the native Windows style
- **Screen / location:** `src/zlog/app.py:99` creates the `QApplication` with no `setStyle`
- **What & why:** `build_stylesheet` restyles buttons, scrollbars, checkboxes and combos, but whatever it doesn't cover (combo arrows, spin boxes, dialogs' group boxes, focus frames) is still drawn by the native style, which differs between Windows 10 and 11 and from the offscreen screenshots the driver takes — so what the review sees is not what the user sees.
- **Recommendation:** `app.setStyle("Fusion")` before the stylesheet is applied, in `app.py` and in the `tests/conftest.py` qapp fixture and `driver.py`, so tests, screenshots and users share one base.

### Low
> Polish.

#### L1. Level counts in the status bar are letters and colons
- **Screen / location:** `src/zlog/core/summary.py:19` (`F:30 E:30 W:30 I:60 D:30`), shown by `main_window.py:3011`
- **What & why:** "F:30 E:30" reads as cryptic beside the friendly "210 lines"; the row chips already teach that coloured letters mean levels, but the status bar drops the colour.
- **Recommendation:** Paint each count as a small level chip + number (the delegate's chip colours), with a tooltip "Fatal 30 · Error 30 · …". Keep `format_level_summary`'s text as the accessible name and for tests.

#### L2. Corners and edges don't match the sibling apps
- **Screen / location:** `src/zlog/ui/theme.py` (`QPushButton` square, scrollbar handles 3 px, checkbox 3 px)
- **What & why:** Square buttons and fields next to 3 px handles are inconsistent within zLog, and differ from RYOS, which is moving to 6 px for fields, panels and dialog buttons.
- **Recommendation:** One `radius` value (6 px) for fields, dialog buttons and the detail pane frame; quiet header buttons from [ui-header-refresh.md](ui-header-refresh.md) use 4 px hover boxes; pills/chips unchanged.

### What already works well
- **Theme tokens in `core/theme.py`** with `build_stylesheet` as the single source — the reason every fix here is a token or a rule, not a widget tweak.
- The **heat scrollbar** and the **error sparkline** + crash count in the status bar: dense, glanceable, worth keeping as they are.
- The **filtered-to-nothing** empty state ("No lines match the current filters.") — short and correct.
- **Splitter state persistence** ([remember-splitter.md](remember-splitter.md)) — M2 only changes the first-run default.

### Deferred
- A full "design tokens shared with RYOS" package (one tokens file both apps read) — worth a Draft plan of its own once both refreshes land.
- Bookmarks dock styling (hidden by default, not reviewed here).

## Scope

- **In:** H1, M1, M2, M3, M4, L1, L2.
- **Out (non-goals):** the header rows and buttons ([ui-header-refresh.md](ui-header-refresh.md)); the log delegate, model and row colours; the theme editor UI beyond validating the new tokens.

## Design

| File | Layer | Change |
|---|---|---|
| `src/zlog/core/theme.py` | core | New tokens `field_border`, `focus_border`, `radius` for every built-in theme; custom themes without them fall back (`field_border` ← `muted`, `focus_border` ← `selection_bg`, `radius` ← 6) |
| `src/zlog/core/contrast.py` (new) | core | `ratio(fg, bg)` per WCAG; used by the tests and by the theme editor's warning for `field_border` vs `window`/`base` |
| `src/zlog/ui/theme.py` | ui | `build_stylesheet`: borders and `:focus` for `QLineEdit`, `QComboBox`, `QSpinBox`, `QPlainTextEdit`; `border-radius: radius` on fields, dialog buttons, detail frame |
| `src/zlog/app.py` | ui (bootstrap) | `app.setStyle("Fusion")` before the stylesheet |
| `tests/conftest.py`, `.claude/skills/run-zlog/scripts/driver.py` | test tooling | Same Fusion call |
| `src/zlog/ui/build.py` | ui | Saved Filters dock per M1 (no duplicate label, min width, empty hint item or overlay, hidden by default when no presets); detail pane first-run size per M2 |
| `src/zlog/ui/main_window.py` | ui | `_update_placeholder` third branch (adb missing) with clickable actions; thin slots only — the empty-state widget with links lives in a new `ui/empty_state.py` |
| `src/zlog/ui/empty_state.py` (new) | ui | The empty-state overlay with optional action links, used by the table's placeholder |
| `src/zlog/ui/level_summary_widget.py` (new) | ui | Chip + count status widget for L1, fed by the counts `format_level_summary` already receives |
| `.claude/skills/run-zlog/scripts/driver.py` | test tooling | Scenarios `no-adb`, `dark-fields`, `first-run` |

## Architecture touch points

- **Threading:** none.
- **Model/proxy:** untouched; L1 reads the same counts the status label gets today.
- **Dependency direction:** tokens and their validation in `core/` (Qt-free); widgets in `ui/`.
- **main_window size:** empty state and level summary are new `ui/` modules; `main_window.py` only wires them.

## Risks & regressions to check

- Start/stop streaming, autoscroll-at-bottom, clear, filtering while data flows (nothing here should touch them; re-check anyway after Fusion).
- The query box's own error tint (`main_window.py:1270`, regex errors) and the search box tint (`:1184-1188`) still show with the new border rules — their per-widget stylesheets must keep the border.
- Fusion changes default metrics: check the header still fits at the minimum width, and dialog layouts (Settings, Log formats, Theme editor) don't clip.
- A user who had the Saved Filters dock open keeps it open (restored state wins over the new default).
- Custom themes saved before this change load and validate.

## Verification

- [ ] `uv run pytest`
- [ ] `uv run ruff check .` and `uv run ruff format --check .`
- [ ] `run-zlog` before/after: `smoke`, `empty`, `populated`, `dark`, `details`, `settings-capture`, `log-formats`, plus new `no-adb`, `dark-fields`, `first-run` — read each in Light and Dark (and Monokai / Solarized Dark for H1)
- [ ] Test: every built-in theme's `field_border` is ≥ 3:1 against `window` and `base`
- [ ] Test: a custom theme without the new tokens loads with the fallbacks
- [ ] Test: with adb missing, the empty state offers Get adb…, Capture this PC, Open a log…, and each calls its flow
- [ ] Test: Saved Filters dock hidden on a fresh profile with no presets, shown after the first save, and a restored "open" state wins
- [ ] Test: detail pane collapsed on a fresh profile, expands on selection, restored `splitter_state` wins
- [ ] Test: `app.style().name()` is Fusion in the app and the qapp fixture

## Open questions

None. Answered by the maintainer on 2026-12-25:

- M1: the Saved Filters dock stays hidden until the first save.
- M2: the detail pane is collapsed on first run.
- L2: adopt the 6 px radius now.
