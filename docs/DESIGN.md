---
version: alpha
name: zLog
description: A dense, quiet, one-line-per-entry desktop log viewer where severity color carries the signal.
colors:
  primary: "#2b6cdb"
  secondary: "#1a73e8"
  surface: "#ffffff"
  on-surface: "#1e1e1e"
  error: "#c62828"
  window: "#f3f3f3"
  header: "#e8e8e8"
  muted: "#9aa0a6"
  field-border: "#80868b"
  focus-border: "#2b6cdb"
  accent: "#2b6cdb"
  accent-text: "#ffffff"
  accent-hover: "#235bbb"
typography:
  body:
    fontFamily: Consolas, Cascadia Mono, SF Mono, Menlo, DejaVu Sans Mono, Courier New
    fontSize: 11pt
    fontWeight: 400
    lineHeight: 1.2
rounded:
  sm: 3px
  md: 6px
spacing:
  sm: 4px
  md: 10px
components:
  button:
    backgroundColor: "{colors.header}"
    textColor: "{colors.on-surface}"
    padding: "3px 10px"
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-text}"
    padding: "3px 10px"
  field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.md}"
    padding: "3px 4px"
  log-row-selected:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
omitted:
  - section: Elevation & Depth
    reason: flat desktop widgets, no shadows
---

# Design system: zLog

Format: Google's DESIGN.md (`google-labs-code/design.md`, spec `alpha`). Tokens above are the Light theme. The source of truth is `src/zlog/core/theme.py`, which holds Light, Dark, Solarized Dark and Monokai.

## Overview

A tool for people who read logs all day. The log table dominates the window; controls support it. Color is spent on severity.

## Colors

`primary` is the selection and checked accent. `error` marks errors and is never the only signal: the level letter carries the same meaning. Warning, error and fatal rows have a tint; every level has its own text color. `accent` fills the one primary button (Start / Stop), with `accent-text` on it and `accent-hover` under the pointer; it also underlines a checked header toggle and marks loaded symbols. `accent-text` holds at least 4.5:1 on `accent` and `accent-hover`, and `accent` 3:1 against `window`, in every built-in theme. `field-border` edges every field and `focus-border` the focused one; both hold at least 3:1 against `window` and `surface` in every built-in theme. A new color is a new `Theme` field, set in all four themes.

## Typography

The log and detail pane use the monospace chain above at 11pt, adjustable by zoom (6 to 28pt) and a user-picked family. Chrome uses Qt's default application font.

## Layout

A tab strip, a header of two rows (the device bar over a full-width filter row), the log table, an optional detail pane and Saved Filters sidebar, and a status bar. Row padding by density: compact 2px, default 4px, comfortable 10px. The message column takes the remaining width. (inferred, please check)

## Shapes

`md` on fields, dialog buttons, link buttons and the detail pane. `sm` on checkboxes and scrollbar handles. Buttons in the main window, and the Symbols popup under its header button, are square-edged.

## Components

Fields: a 1px `field-border`, 2px `focus-border` when focused with the padding reduced by 1px so nothing moves. Buttons: a 1px `muted` border, with hover, pressed and disabled states. Header buttons are quiet: flat with no border at rest, `button-hover` under the pointer, a `focus-border` edge when focused. The one primary button is filled with `accent`; its focus edge is 2px `accent-text`, and disabled it has no fill. A checked header toggle (Follow) keeps normal text with a 2px `accent` underline and no fill. Tabs: flat, underlined in `primary` when selected. Log rows: hover and selected states from the theme. Scrollbar: visible handle over a `header` groove with error ticks. Checkbox: filled `primary` when checked.

## Do's and Don'ts

- Do check a color change in Light and Dark, and keep all four themes complete.
- Do keep the level letter visible wherever color shows severity.
- Do make Start the primary action when idle and Stop while streaming.
- Do give empty, filtered-to-nothing and error states a plain message saying what to do next.
- Don't hard-code a hex value in a widget.
- Don't add controls that push the log table out of the dominant position.
- Don't build a widget per row.

## Platforms

| Platform | Ships | Unit | Notes |
|---|---|---|---|
| web | no | | |
| desktop | yes | px, pt | Windows first; the code is cross-platform |
| mobile | no | | |
| game | no | | |

## States

Every interactive component covers default, hover, focus, pressed and disabled; views cover empty, loading, error and streaming, paused and disconnected. Error is never collapsed into empty.

## Inputs

Mouse and keyboard, at desktop viewing distance, 100-200% scaling, English, left to right. Every command is reachable from a menu or the Ctrl+K palette; dialogs accept Enter and cancel on Esc. Touch and controller are not supported.

## Motion

None. New lines appear without animation.
