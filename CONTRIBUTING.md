# 贡献说明

1. 使用 `python -m uv sync --locked` 安装项目和开发依赖。
2. 安装提交检查：`python -m uv run --locked pre-commit install`。
3. 在独立分支修改；为核心行为、边界和异常处理补充有价值的测试。
4. 运行 pytest、Ruff 检查和格式检查，记录真实 Windows 人工验收结果。
5. 提交消息说明具体变化；不要提交虚拟环境、个人数据、访问令牌或账户信息。
6. 修改依赖后运行 `python -m uv lock`，提交更新的 `uv.lock` 并检查许可。

尚在首次准备环境时，先运行不带 `--locked` 的 `python -m uv sync` 生成锁文件。
GitHub 工作流与 Pull Request 约定将在本地验收后补齐。
