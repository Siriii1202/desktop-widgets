# Changelog

## Unreleased

- 日程底部改为与文字同色、无底色的刷新符号，右侧显示上次更新时间；移除订阅设置按钮。
- 便签移除“＋图片”按钮，改为编辑区右键菜单的“Insert Image…”选项。
- README 调整为产品文档；补充 PR 模板、分支合并与版本发布流程。
- 修复界面测试清理 Qt 窗口时的回调释放顺序。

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
