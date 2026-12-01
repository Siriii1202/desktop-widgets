# Desktop Widgets

一个面向 Windows 的 Python 桌面组件工具，计划包含待办、图文便签和只读 Outlook 当天日程。

**当前阶段：项目结构与依赖配置已建立，组件界面尚在开发。**

## 准备开发环境

需要 Windows、Python 3.10（包含 Tk 与否不影响本项目）及 uv。运行时使用 PySide6。

在项目目录执行：

```powershell
python -m uv sync
```

首次同步会创建 `.venv` 并生成 `uv.lock`。锁文件需要提交；虚拟环境不提交。
生成锁文件后，其他环境使用 `python -m uv sync --locked` 复现依赖。

安装完成后检查核心依赖：

```powershell
python -m uv run --locked python -c "import PySide6, PIL, msal, msal_extensions, requests; print('Dependencies OK; PySide6', PySide6.__version__)"
```

## 开发检查

```powershell
python -m uv run --locked ruff check .
python -m uv run --locked ruff format --check .
python -m uv run --locked pytest
python -m uv run --locked pre-commit install
```

当前尚无行为测试，pytest 将在核心逻辑实现后使用，不能把零测试视为通过。

## 功能设计

详见 [需求说明](docs/requirements.md)。Outlook 连接所需的应用注册及用户授权将在日程接入阶段配置；不把 ChatGPT 中的 Outlook 连接当成桌面程序的登录凭据。

## 数据与隐私

计划将组件内容保存在本机用户数据目录；不提交用户便签、日程或登录凭据。
Outlook 只申请读取所需权限。令牌使用 Windows 支持的加密存储，不能写入源码或 Git。

## 开发进度与课程要求

- [x] 建立独立本地 Git 仓库、Python 项目结构和依赖声明。
- [ ] 由 uv 生成并验证锁文件。
- [ ] 实现桌面组件与本地保存恢复。
- [ ] 接入 Outlook 只读日程。
- [ ] 为核心、边界与异常行为编写 pytest 测试。
- [ ] 通过 Ruff 与 pre-commit 检查。
- [ ] 补齐安装、运行、使用示例和人工验收记录。
- [ ] 检查所有直接及间接依赖的许可证和分发义务。
- [ ] 本地验收后配置 GitHub Actions、版本 Tag 及 GitHub Release。

Docker 与 PyPI 发布不在当前必需范围内。

## Coding Agent 使用说明

本项目使用 ChatGPT / Codex 辅助需求整理、代码编写、调试和测试。
人工核查包括：审阅变更，运行自动检查，在真实 Windows 桌面逐项验证交互、数据保存与恢复，并核对 Outlook 显示内容。
工具执行结果与尚未验证事项应如实记录，不把模拟数据当作真实同步成功。

## 开源与贡献

项目自身源码采用 MIT 许可证，见 [LICENSE](LICENSE)。
第三方依赖各自保留其许可证：尤其发布 PySide6 应用时，需要核查 Qt / PySide6 对应许可及分发要求。
贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
