# Desktop Widgets

一个面向 Windows 的 Python 桌面组件工具，包含待办、图文便签、照片和只读 Outlook 当天日程。

**当前阶段：本地可运行原型。自动测试已覆盖核心行为；桌面效果和真实 Outlook 订阅需要继续验收。**

## 准备开发环境

需要 Windows、Python 3.10 及 uv。运行时使用 PySide6。
背景透明度独立可调。Windows 11 毛玻璃使用原生 Composition 绘制和圆角裁切，与组件同尺寸、同半径；不可用时保留普通半透明背景。

在项目目录执行：

```powershell
python -m uv sync --locked
```

同步会按 `uv.lock` 创建项目自己的 `.venv`。锁文件提交到仓库；虚拟环境不提交。

安装完成后检查核心依赖：

```powershell
python -m uv run --locked python -c "import PySide6, PIL, icalendar, recurring_ical_events, tzlocal, requests; print('Dependencies OK; PySide6', PySide6.__version__)"
```

## 启动与使用

```powershell
python -m uv run --locked python -X utf8 -m desktop_widgets
```

也可以在项目目录运行 `./start.ps1`。启动脚本使用 `pythonw.exe`，不保留控制台。
`-X utf8` 用于兼容 Python 3.10 在中文路径下读取可编辑安装的路径文件。

运行 `./install-start-menu.ps1` 可将“桌面组件”加入当前用户的开始菜单，使用项目图标和相同数据目录，无需管理员权限。移动项目后重新运行此脚本更新快捷方式；可在开始菜单右键固定到开始屏幕。

首次启动显示一个空待办、一张空便签和一个未连接的日程组件：

- 待办：底部输入任务后回车，勾选更新进度；双击直接编辑文字，右键打开任务及循环设置；拖动排序。
- 便签：直接输入文字；Ctrl+V 粘贴图片，或点“＋ 图片”；选中图片后直接拖动四角等比例缩放。
- 照片：从“新建 → 照片”选择图片，拖动图片移动，鼠标靠近右下角时缩放；左上角悬停显示锁按钮。图片铺满圆角区域，改变比例时居中裁切，不拉伸；右键可更换、收起或删除。
- 组件：左上角锁图标切换位置锁定；拖动标题移动、右下角缩放；“···”菜单设置外观、置顶、收起或删除。
- 管理窗口：圆角侧栏布局；新建待办和便签时先输入名称并选择底色。列表支持显示、收起和删除，可多选；删除后从回收站恢复。
- 托盘：重新打开管理窗口、一键隐藏恢复、彻底退出。Ctrl+Alt+W 同样隐藏恢复；占用情况仅记录日志。
- 再次运行启动脚本会唤出已有实例的管理窗口，最小化时也会恢复；旧版本实例需先退出一次才能使用此功能。
- 开机启动：在管理窗口“设置”中启用。初次运行不自动修改系统启动项。
- 日程：按 [Outlook 订阅说明](docs/outlook.md) 获取 ICS 链接，在管理面板的 Outlook 页面粘贴并订阅；不需要 Azure 或微软账号绑定。

开发状态下默认数据目录是项目中的 `.local-data`（已排除 Git）；也可传入 `--data-dir` 指定目录。
重启恢复内容和布局。移动项目时请一同备份数据目录并重新设置开机启动。

## 开发检查

```powershell
python -m uv run --locked ruff check .
python -m uv run --locked ruff format --check .
python -m uv run --locked pytest
python -m uv run --locked pre-commit install
```

测试使用独立临时目录与 Qt 离屏平台，不读写个人便签和 Outlook 订阅数据。
真实桌面、开机启动及账户连接的验收见 [人工检查清单](docs/manual-checks.md)。

## 功能设计

详见 [需求说明](docs/requirements.md)。Outlook 通过发布的 ICS 只读链接读取日程；配置保存在本机，网络请求在后台执行。

## 数据与隐私

组件内容保存在本机数据目录；不提交用户便签、日程或订阅链接。
Outlook 订阅链接保存在本机数据目录；获得链接的人可读取已发布的信息，请妥善保管。
状态使用临时文件替换和上一版备份；数据损坏时尝试恢复备份，无法恢复则报错并保留文件。

## 开发进度与课程要求

- [x] 建立独立本地 Git 仓库、Python 项目结构和依赖声明。
- [x] 由 uv 生成锁文件并安装依赖。
- [x] 实现桌面组件与本地保存恢复的首版本。
- [x] 编写 Outlook ICS 订阅和显示代码（真实链接待本机验收）。
- [x] 为核心、边界与异常行为编写 pytest 测试。
- [x] 通过 Ruff 与 pre-commit 检查。
- [ ] 补齐安装、运行、使用示例和人工验收记录。
- [ ] 检查所有直接及间接依赖的许可证和分发义务。
- [ ] 本地验收后配置 GitHub Actions、版本 Tag 及 GitHub Release。

Docker 与 PyPI 发布不在当前必需范围内。

## 已知限制

- 桌面层保持独立 Qt 绘制，持续跟踪桌面和前台变化维护层级；“显示桌面”、前台应用切换和 Explorer 重启恢复仍需人工验证。
- 毛玻璃接口可用不等于所有 Windows 合成环境都能正确显示，需以实际桌面效果验收为准。
- 当前显示一个 Outlook ICS 订阅，网络更新通过后台线程完成；微软发布内容可能存在更新延迟。
- 尚未进行 GitHub Actions、Tag 和 Release 发布；这不影响本地试用。

## Coding Agent 使用说明

本项目使用 ChatGPT / Codex 辅助需求整理、代码编写、调试和测试。
人工核查包括：审阅变更，运行自动检查，在真实 Windows 桌面逐项验证交互、数据保存与恢复，并核对 Outlook 显示内容。
工具执行结果与尚未验证事项应如实记录，不把模拟数据当作真实同步成功。

## 开源与贡献

项目自身源码采用 MIT 许可证，见 [LICENSE](LICENSE)。
第三方依赖各自保留其许可证：尤其发布 PySide6 应用时，需要核查 Qt / PySide6 对应许可及分发要求。
贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
