---
name: commit
description: Generate read-only emoji-prefixed Conventional Commit messages or create focused local commits from staged changes or a clear user-authorized unstaged scope.
metadata:
  author: adonis
---

# Commit

**When to use** — “commit 一下”、“commit 这次修复”、“只提交”和“全部提交”要求本地提交。“写提交信息”或“生成、推荐或改写 commit message”只写消息。要求推送时不用此技能。

- **message-only** 只生成、推荐或改写 commit message。材料足够就直接写。否则只读指定范围并说明排除的暂存项。默认看暂存区，其次取唯一明确的变更。范围不清只问范围。写完即止，不运行 `git add`、`git commit`，不改工作树、暂存区或 `.gitignore`。
- **execute-commit** 仅限明确要求本地提交，包括单独的 `/commit` 或 `$commit`。只要求解释或禁止写入时，判断范围后就停。不 push。
- 上次提交结果不明，先按[异常处理](references/hooks.md)核实再决定是否重试。

## 选范围

提交前在仓库根目录查一次状态。只写消息时按需查。

```bash
git --no-optional-locks status --porcelain=v2 --branch -unormal
```

记下 `# branch.oid` 作为原 HEAD。`1` 或 `2` 后的 XY 分别表示暂存和未暂存，`.` 表示无变化，`?` 是未跟踪。遇 `u` 冲突先停。无变更就说明。

- **有暂存**就只提交暂存内容，不补同文件的未暂存部分。与指定提交范围不符时，保持原样，说明差异并请用户选择或拆分。
- **无暂存**取指定范围，否则取唯一安全文件或本轮能从 diff 核实的同一任务。排除无关旧改动，不按目录猜。不要求用户先暂存或再说“全部提交”。

## 核对改动

先看路径。仅在执行提交且遇未跟踪项、疑似密钥或隐私、依赖、产物、缓存或本机杂项时读 [Ignore vs Commit](references/ignore-vs-commit.md)。不回显敏感值。

暂存看 `git diff --cached`，未暂存看 `git diff -- <path>`，新文件只读必要内容。候选内容疑似泄密即停。范围不清、混有无关任务或整文件暂存会越界时，先问如何拆分。已要求拆分则按明确路径逐组提交和核对。

需暂存时用 `git add -- <path...> && git diff --cached`。逐个列出核过的文件，特殊路径用引号及 `git --literal-pathspecs`。即使“全部提交”也禁用 `git add .`、`-A` 和从完整 status 构造的 `--pathspec-from-file`。核对完整暂存 diff，范围不符即停。

## 写消息

用户指定的最终消息原样用。否则遵守仓库约定（`commitlint`、`CONTRIBUTING`、`AGENTS.md`、`CLAUDE.md`）。两者都没有时，只按以下配对手写 `emoji type(scope): subject`，不等 hook 补 emoji。

- ✨ feat 新功能，🐛 fix 修复，📝 docs 仅文档，🎨 style 仅格式，♻️ refactor 重构
- ⚡️ perf 性能，✅ test 测试，🏗️ build 构建或依赖，👷 ci 持续集成，🔧 chore 配置等杂项

header ≤ 250 字符。scope 可省，取模块、功能或目录名。subject 用小写开头的祈使句，末尾无句号。可选 body 说明原因，每行 ≤ 300 字符。

## 提交并核对

按仓库要求做相关检查。纯文档按需查格式、链接或索引，代码和配置按影响跑 lint、类型检查或测试。同轮同内容已通过就复用，仓库要求时重跑。内容变动须复核范围并重跑相关检查。失败先停。

保留 hooks，除非用户明确要求，否则不用 `--no-verify` 或 `HUSKY=0`。替换示例消息，用带引号的 HEREDOC 一次提交并核对。结束标记不能与消息行相同。

```bash
git commit -m "$(cat <<'EOF'
📝 docs(design): add review link
EOF
)" && git status --short --branch -unormal && git log -1 --format='%h %s' --name-status
```

按 hash 前缀核实 HEAD 前移且路径相符才报成功。命令失败、结果不符或 hook 改写文件时读异常处理。

报告实际 hash、subject、提交路径、检查结果及剩余文件（或工作树干净）。忽略或跳过的路径按原因分组，当轮说明路径或规则、原因、处理动作及 `.gitignore` 是否修改和提交。停下时也要说明。
