# Plans

zLog uses **plan-first** development: before writing code for any feature, fix, or
notable change, write a plan here and get it approved. Plans are living documents —
update the status as work proceeds, and mark it Done when shipped.

## Why

A short plan front-loads the thinking that keeps zLog's invariants intact (Qt-free
`core`, one-way `ui → adb → core` deps, workers reaching the UI only via signals,
a virtualized model). It also gives a place to agree on scope before code exists,
which is cheaper than reworking a built feature.

## How to use

- **One plan per purpose.** Split a large effort into several focused files
  (e.g. `device-picker.md`, `package-filter.md`, `save-load.md`) rather than one
  giant plan. A plan should be readable in a couple of minutes.
- **Start from the template.** Copy `TEMPLATE.md` to `docs/plans/<short-slug>.md`
  and fill it in.
- **Get it approved before implementing.** The `add-zlog-feature` and
  `review-zlog-ui` skills require an approved plan before code changes.
- **Keep the status line current:** `Draft → Approved → In progress → Done`
  (or `Abandoned`, with a one-line reason).
- **Keep this index updated** — add a row when you create a plan.
- **Archive finished plans.** A Done, Abandoned or Superseded plan moves to
  `docs/archive/`, and its row moves to the [archive index](../archive/README.md).

For the prioritized, cross-release picture these plans execute against, see the
[project roadmap](../ROADMAP.md).

## Index

| Plan | Status | Summary |
|---|---|---|
| [release-1.5.0.md](release-1.5.0.md) | Approved | Header refresh, Android crash reports and file explorer; release locked until the maintainer says so |
| [ui-header-refresh.md](ui-header-refresh.md) | In progress | UI review 2026-12: one primary Start/Stop, quiet header buttons, symbol row into a Symbols popup, simpler App group |
| [custom-log-format-preset.md](custom-log-format-preset.md) | Draft — optional follow-up, blocked on sample lines | Ship one project's format as a built-in default, after the editor exists |
| [multi-line-entries.md](multi-line-entries.md) | Draft — deferred | Stack traces/payloads as one entry — recorded so the decision isn't re-litigated |
| [backlog.md](backlog.md) | Ideas | Candidate features to implement later (design sketches + effort) |

Finished plans are in the [archive index](../archive/README.md).
