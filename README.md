# Desktop Widgets

Windows 桌面待办、图文便签、照片展示及只读 Outlook 日程。每个组件独立移动、缩放、锁定、隐藏，重启后恢复内容和位置。

## 安装与运行

需要 Windows、Python 3.10–3.14。原生毛玻璃需要 Windows 11，其他环境使用普通透明背景。
在项目目录的 PowerShell 执行：

```powershell
python -m pip install uv==0.13.10
python -m uv sync --locked
python -m uv run --locked python -X utf8 -m desktop_widgets
```

也可运行 `./start.ps1`，使用 pythonw 后台启动。再次启动会唤出已有管理窗口。
`./install-start-menu.ps1` 将快捷方式加入当前用户的开始菜单，移动项目后需重新运行。
关闭管理窗口后组件仍保留；从托盘菜单退出整个程序。

从 [Release](https://github.com/Siriii1202/desktop-widgets/releases) 下载 wheel 后也可以安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\desktop_widgets-0.1.0-py3-none-any.whl
.\.venv\Scripts\python.exe -X utf8 -m desktop_widgets
```

依赖由 pip 单独安装。严格复现环境时，使用包含 `uv.lock` 的源码归档及前面的锁定安装命令。
查看版本：`python -m desktop_widgets --version`。

## 使用示例

- 管理面板选择“新建”，先输入名称和底色；支持多个待办、便签和照片。
- 待办：输入“背单词”并回车；双击文字直接编辑，右键设置循环，拖动排序，勾选后更新进度。
- 便签：直接输入文字，Ctrl+V 粘贴图片；拖动图片四角调整大小。
- 照片：选择本地图片，拖动改变位置，右下角改变尺寸；左上角悬停显示锁定图标。
- 日程：在“订阅设置”粘贴 Outlook 发布的 ICS 链接，显示当天时间、标题和地点。
  详见 [Outlook 订阅说明](docs/outlook.md)，不需要 Azure 或微软账号绑定。
- 各组件通过左上角锁定、右上角菜单设置颜色、透明度及置顶。拖动标题移动，右下角调整尺寸。
- 管理面板支持多选显示、收起和删除，删除后可从回收站恢复。
- 托盘菜单可一键隐藏/恢复、打开管理面板及退出。Ctrl+Alt+W 可用时也能隐藏/恢复。
- 开机启动在管理面板“设置”中启用，安装过程不自动更改启动项。

## 数据与隐私

源码运行的数据位于项目的 `.local-data`；wheel 安装位于 `%LOCALAPPDATA%/DesktopWidgets`。
可用 `--data-dir` 指定其他目录。更新程序前建议备份该目录；移动源码项目时一起移动。
状态保存采用临时文件替换并保留上一份备份。用户内容、图片、日志、日历地址及虚拟环境均排除 Git。

ICS 为只读订阅，程序不会修改 Outlook 日历。拥有发布链接的人可以读取相应内容，请保密；
抓取在后台进行，并限制 HTTPS 主机、响应大小和超时。发布端的更新可能存在延迟。

## 开发与验证

```powershell
python -m uv sync --locked --dev
python -m uv run --locked ruff check .
python -m uv run --locked ruff format --check .
python -m uv run --locked pytest
python -m uv run --locked pre-commit install
python -m uv run --locked pre-commit run --all-files
python -m uv build --no-sources
python scripts/check_release.py --history --dist-dir dist
```

测试使用临时目录和 Qt 离屏平台，不接触个人笔记及真实日历。
[CI](.github/workflows/ci.yml) 在干净 Windows 环境按 `uv.lock` 安装，测试 Python 3.10、3.13，
执行 Ruff、pytest、pre-commit、构建、内容检查及独立环境 wheel 启动检查。

用户已在 Windows 本机验收桌面显示、相同尺寸和半径的毛玻璃圆角及实际 ICS 订阅。
[验证记录](docs/validation.md) 区分自动检查和人工验收，
[人工清单](docs/manual-checks.md) 保留 Explorer 重启、多显示器等后续检查项。
受限执行环境无法建立命名管道时，仅本地使用 `DESKTOP_WIDGETS_TEST_NO_IPC=1` 跳过 IPC 用例；CI 不设置该变量。

## 课程要求与发布

| 要求 | 对应文件或流程 |
| --- | --- |
| 可运行功能及示例 | 上面的安装和使用说明；src/desktop_widgets |
| Git 与依赖管理 | 有意义的迭代提交、pyproject.toml、uv.lock |
| 测试与质量 | tests、Ruff 配置、.pre-commit-config.yaml |
| 持续集成 | .github/workflows/ci.yml；干净环境锁定安装及 wheel 检查 |
| 开源文档及许可 | LICENSE、CONTRIBUTING.md、THIRD_PARTY_NOTICES.md、docs/licenses |
| 版本发布 | CHANGELOG.md、版本 Tag 及 GitHub Release；远端执行结果以发布页为准 |
| Agent 使用说明 | 下文的用途与人工核查方式 |

v0.1.0 发布物为本项目 wheel、sdist 及 GitHub 源码归档，包含帮助及许可声明。
不捆绑 Qt DLL、虚拟环境或用户资料。构建输出在 dist 中，发布前检查 Git 历史和归档内容。
[更新记录](CHANGELOG.md) · [Actions](https://github.com/Siriii1202/desktop-widgets/actions) ·
[Release](https://github.com/Siriii1202/desktop-widgets/releases)

## Coding Agent 使用说明

使用 ChatGPT / Codex 协助需求整理、实现、调试、测试、文档及发布准备。
人工核查包括逐项提出交互要求、真实 Windows 桌面试用、重启和数据恢复检查、核对 Outlook 日程。
自动测试验证核心行为、边界与异常；真实显示效果由用户验收。未验证场景保留在人工清单中。

## 开源与贡献

项目代码使用 [MIT](LICENSE)。依赖各自保留许可；详见 [第三方声明](THIRD_PARTY_NOTICES.md)。
图标由项目自行绘制，未包含第三方图片素材。贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。


维护者发布：在已登录 GitHub CLI 的 PowerShell 运行 `./scripts/publish.ps1`。
脚本验证账号和工作区，推送真实提交历史，等待 CI 成功，再创建 v0.1.0 Tag 与 Release。
如果 CI 失败，先修复并提交，再重新运行。脚本不覆盖已有标签及 Release 资源。
