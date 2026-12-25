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
typography:
  body:
    fontFamily: Consolas, Cascadia Mono, SF Mono, Menlo, DejaVu Sans Mono, Courier New
    fontSize: 11pt
    fontWeight: 400
    lineHeight: 1.2
rounded:
  sm: 3px
spacing:
  sm: 4px
  md: 10px
components:
  button:
    backgroundColor: "{colors.header}"
    textColor: "{colors.on-surface}"
    padding: "3px 10px"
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

`primary` is the selection and checked accent. `error` marks errors and is never the only signal: the level letter carries the same meaning. Warning, error and fatal rows have a tint; every level has its own text color. A new color is a new `Theme` field, set in all four themes.

## Typography

The log and detail pane use the monospace chain above at 11pt, adjustable by zoom (6 to 28pt) and a user-picked family. Chrome uses Qt's default application font.

## Layout

A device bar over a full-width filter row, a tab strip, the log table, an optional detail pane and Saved Filters sidebar, and a status bar. Row padding by density: compact 2px, default 4px, comfortable 10px. The message column takes the remaining width. (inferred, please check)

## Shapes

`sm` on checkboxes and scrollbar handles. Other controls are square-edged.

## Components

Buttons: a 1px `muted` border, with hover, pressed and disabled states. Tabs: flat, underlined in `primary` when selected. Log rows: hover and selected states from the theme. Scrollbar: visible handle over a `header` groove with error ticks. Checkbox: filled `primary` when checked.

## Do's and Don'ts

- Do check a color change in Light and Dark, and keep all four themes complete.
- Do keep the level letter visible wherever color shows severity.
- Do make Start the primary action when idle and Stop while streaming. (inferred, please check)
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

Mouse and keyboard. Every command is reachable from a menu or the Ctrl+K palette; dialogs accept Enter and cancel on Esc. Touch and controller are not supported.

## Motion

None. New lines appear without animation.
