# 贡献说明

1. 使用 `python -m uv sync --locked` 安装项目和开发依赖。
2. 安装提交检查：`python -m uv run --locked pre-commit install`。
3. 在独立分支修改；为核心行为、边界和异常处理补充有价值的测试。
4. 运行 pytest、Ruff 检查和格式检查，记录真实 Windows 人工验收结果。
5. 提交消息说明具体变化；不要提交虚拟环境、个人数据、访问令牌或账户信息。
6. 修改依赖后运行 `python -m uv lock`，提交更新的 `uv.lock` 并检查许可。

尚在首次准备环境时，先运行不带 `--locked` 的 `python -m uv sync` 生成锁文件。
提交 Pull Request 时说明问题、改动及验证结果。GitHub Actions 自动运行 Windows 检查。
界面改动请附合成数据截图和人工验证结果；新增依赖或素材时更新 THIRD_PARTY_NOTICES.md。
贡献代码采用 MIT 许可。不要提交真实订阅链接、用户图片或凭据。

## 分支与 Pull Request

所有后续改动在 feature/、fix/ 或 chore/ 分支完成，通过 Pull Request 合并到 master。
不直接推送 master。即使由同一维护者开发，也应保留 PR 描述、CI 结果及人工检查记录。

```powershell
git switch master
git pull --ff-only origin master
git switch -c feature/short-description
# 修改并检查后提交
git add <changed-files>
git commit -m "Describe the change"
git push -u origin feature/short-description
gh pr create --base master --fill
```

PR 需说明问题、用户可见变化及验证结果，更新 CHANGELOG.md 的 Unreleased 条目。
等待两个 Python 版本的 CI 通过，再检查差异并合并。单人项目可以自查后合并，
无需虚构其他审查者。维护者应在 GitHub 分支规则中要求 PR 和两个 CI 检查通过。

## 更新日志与版本发布

CHANGELOG.md 的 Unreleased 记录已开发但尚未发版的改动。
GitHub Release 的说明和附件对应固定版本，不会随 master 自动更新。
发布新版本时，将 Unreleased 整理为新版本条目，同步代码及 pyproject.toml 版本，
更新 uv.lock 和发布说明，通过 PR 合并后再创建新 Tag、构建并上传匹配的发布文件。
已公开的历史标签不移动，旧安装包不冒充新版本。
