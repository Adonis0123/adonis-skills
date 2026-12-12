# 跨调用台账

## 创建、写入和故障

在目标仓库调用本技能里的 `<skill-dir>/scripts/scope-state.sh <冻结范围>`，每个选择器单独传参，含通配符的选择器加引号。按返回的 JSON 定位，不自己拼仓库名。

- `ledger` 位于 `${AGENT_STATE_DIR:-$HOME/.local/state}/architecture-hardening-loop/ledgers/<repoKey>.md`。同仓 worktree 共享台账。无 origin 时用 Git 公共目录所在文件夹名及路径哈希。
- 有 origin 时，脚本直接用原值按旧规则生成 `repoKey`。只有全小写英文字母组成的协议头才会去掉。再去掉首个 `@` 及之前的内容、末尾斜杠和末尾的 `.git`，把冒号和斜杠转成连字符并清理文件名。查询和片段也可能进入路径。报告路径时隐去敏感参数。
- `originId` 单独计算，用来区分旧键相同的来源。脚本把 `git@host:team/repo.git` 和 `https://host/team/repo.git` 视为同一来源。绝对路径 `git@host:/team/repo.git` 则对应 `ssh://git@host/team/repo.git`。其他 SSH 账号的相对路径按用户区分。本地路径中的 `?`、`#` 和其后的内容都参与计算。
- 有 `originId` 却没有 `ORIGIN` 标记时，先用路径和证据核对旧记录的归属。只带入可核实的本仓记录。归属不明的要报告，不据此跳过扫描。首次获准写入时先追加一行 `ORIGIN | <originId>`，读回首个标记。若另一仓抢先写入，重跑脚本后再写处置或 `RUN`。没有 origin 不写标记。
- 只有首个 `ORIGIN` 与本仓不符才改用 `origin-<originId>`。若该键也由其他仓库占用，脚本依次尝试加 `-1`、`-2`。只要换键，每次都返回原路径 `legacyLedger`，即使新台账已有记录。读旧台账，在 `Durable ledger` 列出两条路径和核对结果。旧标记之前能证实属于本仓且尚未带入的处置和 `RUN`，获准后才按原顺序追加到新台账。不得复用他仓的记录或改写旧台账。
- `digest` 按路径和 Git blob 内容计算，包含跟踪及未忽略的未跟踪文件，跳过删除项，符号链接只计链接本身。与分支、HEAD 无关。`packages/core` 和 `packages/core/**` 选中相同路径时可命中同一条 `RUN`。`fileCount` 必须大于 0。执行失败、无效 JSON 或台账无法读取时不能假定命中。
- 首写时才用 `mkdir -p` 创建缺失目录。Codex、Cursor 等宿主的沙箱可能禁止状态目录写入。此时保留会话台账，报告 `Durable ledger: unwritable (<path>)`，说明可将 `AGENT_STATE_DIR` 指向可写目录或开放该路径。不改写到项目中。用户禁写时同样遵守。脚本本身只输出 JSON，不创建目录或写台账。
- 并行 worktree 可同时追加。每条只用一次单行追加，禁止插入、覆盖、排序或重写。字段内的换行或分隔符要转义。证据写一行摘要和路径，不写评审包内容、凭证或客户数据。

```text
CANDIDATE | 2026-12-08 | <fingerprint> | Backlog | reconsider: <trigger> | evidence: <one line> | scope: <paths> | round: 1
CANDIDATE | 2026-12-08 | <fingerprint> | Reject | counter-evidence: <one line> | scope: <paths> | round: 1
CANDIDATE | 2026-12-08 | <fingerprint> | Fixed (Architecture) | check: <path or none> | scope: <paths> | round: 1
RUN | 2026-12-08 | scope: <paths> | digest: <digest> | result: NO_ACTIONABLE_FINDINGS | fixed: 1 | backlog: 3 | rejected: 2
```

## 重开和明确点名

先核对与本范围相关的最新处置和触发条件，不能只取上一行 `RUN` 的数量。历史成功摘要不覆盖后来未解决的 Fix、新伤害、ADR 改变或用户授权。触发后追加引用触发证据的新处置，未触发的候选保持原处置。只有已审定的成功记录可以跳过扫描，活跃 Goal 仍需本次证据。

用户看过触发条件后仍点名某几条 Backlog，才允许只对这些项用 `user-override` 提前列入本批 Fix。仍守范围、暂停、验证和复审要求。实施前记录授权，修妥后记 `Fixed (user-override)`，别计作扫描准入。清理全部存量另开有清单和轮次预算的任务。

## 第二次同类修复

按知识分叉或 Seam 泄漏的类型找历史 `Fixed`，不限相同 fingerprint。例如同一层再次手抄另一层的规则。修复时把规则放回 owner，并在现有测试或 lint 框架内加一条能拦住同类错误的机械检查。只在允许范围内、几十行可完成时加，登记 `check: <path>`。不满足就写 `check: none` 和原因，不扩大范围。只加检查文件，不新建 CI job，改团队共用 CI 先问。

## 经验与记录边界

经验单独存于入口指定的经验目录，每条一个 `<slug>.md`。报告前至多新增或更新一条，相同内容更新原条目。必须同时有以下三项。

- `cue` 描述适用的代码形态，去掉本仓路径、模块名和业务事实。
- `lesson` 给出哪类候选值得修，哪些应 Reject 或 Backlog 及理由。
- `evidence` 引用 Reviewer verdict、Evidence id 或复扫前后对照。

单有 `NO_ACTIONABLE_FINDINGS` 不够。没有对照证据就不写。禁止评审打分、凭证和私有数据。对未来维护者有用的设计取舍，可以提议在仓库 ADR 目录记录。须经用户同意才写。
