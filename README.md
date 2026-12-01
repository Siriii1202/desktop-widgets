# Desktop Widgets

一个面向 Windows 的 Python 桌面组件工具，包含待办、图文便签和只读 Outlook 当天日程。

**当前阶段：本地可运行原型。自动测试已覆盖核心行为；桌面效果和真实 Outlook 账户需要继续验收。**

## 准备开发环境

需要 Windows、Python 3.10 及 uv。运行时使用 PySide6。
系统毛玻璃使用 Windows 11 22H2 及以上版本的背景接口；不支持时回退到实色。

在项目目录执行：

```powershell
python -m uv sync --locked
```

同步会按 `uv.lock` 创建项目自己的 `.venv`。锁文件提交到仓库；虚拟环境不提交。

安装完成后检查核心依赖：

```powershell
python -m uv run --locked python -c "import PySide6, PIL, msal, msal_extensions, requests; print('Dependencies OK; PySide6', PySide6.__version__)"
```

## 启动与使用

```powershell
python -m uv run --locked python -X utf8 -m desktop_widgets
```

也可以在项目目录运行 `./start.ps1`。启动脚本使用 `pythonw.exe`，不保留控制台。
`-X utf8` 用于兼容 Python 3.10 在中文路径下读取可编辑安装的路径文件。

首次启动显示一个空待办、一张空便签和一个未连接的日程组件：

- 待办：底部输入任务后回车，勾选更新进度；双击或右键编辑任务及循环，拖动排序。
- 便签：直接输入文字；Ctrl+V 粘贴图片，或点“＋ 图片”；点击图片后用“图片尺寸”调整宽度。
- 组件：拖动标题区域移动；右下角调整大小；“···”菜单设置外观、锁定、置顶、收起或删除。
- 管理窗口：新建多个待办或便签，从组件列表打开收起的组件，从回收站恢复删除的组件。
- 托盘：重新打开管理窗口、一键隐藏恢复、彻底退出。Ctrl+Alt+W 同样隐藏恢复；占用时有提示。
- 开机启动：在管理窗口“设置”中启用。初次运行不自动修改系统启动项。
- 日程：按 [Outlook 连接说明](docs/outlook.md) 完成本人授权，再读取真实当天日程。

开发状态下默认数据目录是项目中的 `.local-data`（已排除 Git）；也可传入 `--data-dir` 指定目录。
重启恢复内容和布局。移动项目时请一同备份数据目录并重新设置开机启动。

## 开发检查

```powershell
python -m uv run --locked ruff check .
python -m uv run --locked ruff format --check .
python -m uv run --locked pytest
python -m uv run --locked pre-commit install
```

测试使用独立临时目录与 Qt 离屏平台，不读写个人便签和 Outlook 登录数据。
真实桌面、开机启动及账户连接的验收见 [人工检查清单](docs/manual-checks.md)。

## 功能设计

详见 [需求说明](docs/requirements.md)。Outlook 需要独立的应用注册及本人授权，不能把 ChatGPT 中的 Outlook 连接当成桌面程序的登录凭据。

## 数据与隐私

组件内容保存在本机数据目录；不提交用户便签、日程或登录凭据。
Outlook 只申请 `Calendars.ReadBasic` 委托权限。令牌使用 Windows DPAPI 加密，不能写入源码或 Git。
状态使用临时文件替换和上一版备份；数据损坏时尝试恢复备份，无法恢复则报错并保留文件。

## 开发进度与课程要求

- [x] 建立独立本地 Git 仓库、Python 项目结构和依赖声明。
- [x] 由 uv 生成锁文件并安装依赖。
- [x] 实现桌面组件与本地保存恢复的首版本。
- [x] 编写 Outlook 只读连接和显示代码（真实账户待授权验收）。
- [x] 为核心、边界与异常行为编写 pytest 测试。
- [x] 通过 Ruff 与 pre-commit 检查。
- [ ] 补齐安装、运行、使用示例和人工验收记录。
- [ ] 检查所有直接及间接依赖的许可证和分发义务。
- [ ] 本地验收后配置 GitHub Actions、版本 Tag 及 GitHub Release。

Docker 与 PyPI 发布不在当前必需范围内。

## 已知限制

- 桌面层依赖 Explorer WorkerW 的未公开行为，仍需验证当前系统上的“显示桌面”和 Explorer 重启恢复。
- 毛玻璃接口可用不等于所有 Windows 合成环境都能正确显示，需以实际桌面效果验收为准。
- 当前只显示一个所选 Outlook 日历，网络更新通过后台线程完成。
- 尚未进行 GitHub Actions、Tag 和 Release 发布；这不影响本地试用。

## Coding Agent 使用说明

本项目使用 ChatGPT / Codex 辅助需求整理、代码编写、调试和测试。
人工核查包括：审阅变更，运行自动检查，在真实 Windows 桌面逐项验证交互、数据保存与恢复，并核对 Outlook 显示内容。
工具执行结果与尚未验证事项应如实记录，不把模拟数据当作真实同步成功。

## 开源与贡献

项目自身源码采用 MIT 许可证，见 [LICENSE](LICENSE)。
第三方依赖各自保留其许可证：尤其发布 PySide6 应用时，需要核查 Qt / PySide6 对应许可及分发要求。
贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
