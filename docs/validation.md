# 验证记录

## 自动检查

- GitHub Actions 在 Windows 的 Python 3.10、3.13 环境中执行锁定安装、测试、Ruff、pre-commit、构建及 wheel 安装检查。
- 非 GUI 测试统一执行，27 项 GUI 用例逐项使用独立进程；子进程失败或原生崩溃会使检查失败。
- 本地受限环境的 IPC 用例跳过；GitHub Windows CI 不设置跳过变量。
- 安装包检查涵盖帮助文件、模块导入、Qt 初始化及用户数据目录。
- 发布内容检查覆盖 Git 历史及 wheel/sdist，检查个人数据路径、订阅地址及凭据特征。

## Windows 实机检查

已确认桌面组件显示、毛玻璃圆角、实际 Outlook ICS 订阅、单色刷新图标、英文图片菜单和原有内容保留。
完整场景列表见 [人工测试清单](manual-checks.md)，未验证场景保留为待检查项。

## 版本与证据

- [v0.1.1](https://github.com/Siriii1202/desktop-widgets/releases/tag/v0.1.1)：wheel、源码包及 SHA256 校验文件。
- [功能及测试调整 PR #4](https://github.com/Siriii1202/desktop-widgets/pull/4)。
- [v0.1.1 PR 的完整 CI](https://github.com/Siriii1202/desktop-widgets/actions/runs/46920519410)。
- [发布检查入口 PR #6](https://github.com/Siriii1202/desktop-widgets/pull/6)。
- [代码与行为审查](review-v0.1.1.md)。

各次构建结果以对应提交的 Actions 记录为准；实现和调试过程可从提交历史查看。
