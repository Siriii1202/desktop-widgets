# Changelog

## 0.1.1 — 2026-12-02

- Simplify agenda controls to a monochrome refresh symbol and update timestamp.
- Move note image insertion to the editor context menu (Insert Image…).
- Run GUI tests in separate processes to prevent native Qt state leaking across cases.
- Explicitly select the CPython runtime for Windows CI.

## 0.1.0 — 2026-12-02

First source release for Windows desktop widgets.

- Multiple task lists, illustrated notes, photo frames and a daily agenda.
- Direct task editing, recurrence, drag ordering, per-widget colors and locking.
- Rounded Windows 11 glass clipped to the same outline as the foreground card.
- Read-only Outlook ICS subscriptions; Microsoft account/Azure setup removed.
- Local persistence and backup, tray controls, startup and Start menu shortcut.
- Locked uv environment, pytest, Ruff, pre-commit and Windows GitHub Actions.
- Wheel/sdist packaging, dependency notices and release privacy checks.

Desktop visuals and calendar access were manually accepted on the developer's
Windows machine. Multi-monitor and Explorer restart scenarios remain on the manual
checklist. This release contains Python packages, not a standalone executable.
