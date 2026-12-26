# Feature backlog — candidate features (to implement later)

- **Status:** Ideas (each item becomes its own Approved plan when we pick it up)
- **Owner:** unassigned
- **Created:** 2026-07-14

## Status (2026-08-20)

Seven new candidates from a brainstorm session each got a Draft plan directly
(see the [plans index](README.md)) rather than sitting here as one-liners:
[network-log-source.md](../archive/network-log-source.md), [json-field-filter.md](../archive/json-field-filter.md),
[directory-glob-follow.md](../archive/directory-glob-follow.md), [docker-log-source.md](../archive/docker-log-source.md),
[cross-tab-search.md](../archive/cross-tab-search.md), [watch-webhook-notify.md](../archive/watch-webhook-notify.md),
[bookmark-note-export.md](../archive/bookmark-note-export.md). None are Approved yet — each
still needs a deliberate yes (see `docs/ROADMAP.md`: "a new feature idea gets a
plan and a deliberate decision, not a reflexive yes") before implementation starts.

This file stays as the place new raw ideas land before they earn a plan.

Everything previously listed here has either shipped (see the
[plans index](README.md)) or been written up:

| Was a backlog item | Now |
|---|---|
| Live file-follow (`tail -f`) | [file-follow.md](../archive/file-follow.md) |
| Windows Event Log source | [windows-event-log.md](../archive/windows-event-log.md) |
| ETW tracing | [etw-tracing.md](../archive/etw-tracing.md) |
| Persist tabs across launches | [persist-tabs.md](../archive/persist-tabs.md) |
| Theme editor | [theme-editor.md](../archive/theme-editor.md) |
| Watch action: run a command | [watch-run-command.md](../archive/watch-run-command.md) |
| Print / PDF export | [pdf-export.md](../archive/pdf-export.md) |
| Richer per-tab status | [tab-polish.md](../archive/tab-polish.md) |
| Drag-reorder tabs | [tab-polish.md](../archive/tab-polish.md) |
| Close-tab confirmation while recording | [tab-polish.md](../archive/tab-polish.md) |

## Suggested order

Not binding, but this is the order that maximizes value per unit of risk:

1. **[file-follow.md](../archive/file-follow.md)** — closes the last real gap in "debug any
   app" (apps that log to a file), and it's cross-platform, so it's fully testable
   in CI rather than only by hand on Windows.
2. **[tab-polish.md](../archive/tab-polish.md)** and **[persist-tabs.md](../archive/persist-tabs.md)** —
   small, self-contained, and they compound with the tab work already shipped.
3. **[watch-run-command.md](../archive/watch-run-command.md)**,
   **[pdf-export.md](../archive/pdf-export.md)**, **[theme-editor.md](../archive/theme-editor.md)** —
   independent conveniences, pick by appetite.
4. **[windows-event-log.md](../archive/windows-event-log.md)** — valuable but adds a
   Windows-only dependency (pywin32).
5. **[etw-tracing.md](../archive/etw-tracing.md)** — only if the cheaper sources prove
   insufficient. Deliberately last.

## Notes

New ideas go here first as a one-liner. When we pick one up, copy `TEMPLATE.md`
to a focused plan, set it **Approved**, and implement — keeping zLog's invariants
(logic in Qt-free `core/` with unit tests, UI driven via signals, model
virtualized).
