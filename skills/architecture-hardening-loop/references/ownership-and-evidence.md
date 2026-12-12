# Goal 归属与证据失效

## 确认归属

只有用户明确要求创建或管理 Goal，或存在 active Goal、可核对的 parent contract，才需要 `goal-gate`。扫描前只读，不创建、替换或结束 Goal。用宿主工具、产品状态或调用方契约核对 objective、冻结范围、Done condition 和完成权。没有 native getter 仍可用可核验的父契约。已有 Goal 却证据不足时按冲突处理。

| 关系                  | 行动与完成权                                                                                                                                                                                          |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `none`                | 仅当用户明确要求创建、本轮事前 consult 后已确认至少一个 Fix、安全条件通过时，才创建覆盖本范围、验证和 `NO_ACTIONABLE_FINDINGS` 的 Goal，记 `created-by-loop`。首轮零 Fix 或未获授权记 `not-created`。 |
| `exact-same-goal`     | 本次负责完整目标，继续已有 Goal。`Decision: set-now`，`Next: continue active goal`。全部 Done condition 满足后可完成，包括首轮零 Fix。                                                                |
| `broader-compatible`  | 父目标的范围和完成条件包含本次检查。`Next: continue active goal`。仅报 `Goal: active-checkpoint`，保留完整父目标及后续审计等条件，由父编排器完成。                                                    |
| `conflicting/unclear` | `Decision: defer`，扫描前 `HUMAN_GATE`，报 `Goal: deferred-conflict`。只问如何处理目标冲突或归属。                                                                                                    |

永不创建嵌套 Goal。Loop 有完成权也要等本次 `NO_ACTIONABLE_FINDINGS`、全部必要验证、完整 Done condition 和修后同证据复审均有证明，且没有 open Fix 或 `awaiting_user_decision`。首轮零 Fix 用终态 consult 和本次证据，不虚构 review。未满足时已有目标保持活动。

## 宿主完成方式

只用当前宿主实际提供的能力。`Goal: completed` 是报告状态，不能代替宿主动作。

- **Codex** 用 `get_goal` / `create_goal` 和只接收状态的 `update_goal`。完成时用 `status: complete`，不用 Grok 的 `message`、`completed`、`blocked_reason`。
- **Grok** 由用户启动 `/goal`，不要求再次粘贴，不虚构 `create_goal` 或 `get_goal`。进行中只可用 `update_goal` 的 `message` 记录进度。完成时用 `completed: true`，可附 `message`，不用 Codex 的 `status: complete` / `status: blocked`。
- **Antigravity / Claude Code** 的 `agy-slash` / `claude-code-slash` 用对话和 stop hook。没有 `get_goal`、`create_goal` 或 `update_goal`，不用 Codex 或 Grok 字段。不得输出替换用的 `/goal`，也不得要求用户再粘贴一条 `/goal`。在 agy 中这会取消当前目标。有 Fix 或只负责父目标一部分时仅报进度。能完成时，直接在对话中列 `NO_ACTIONABLE_FINDINGS`、实际验证命令与结果、最终 `Evidence id`，供 stop hook 核验。
- **Cursor 等其他宿主** 按实际工具合同处理。父契约可以证明 checkpoint。未提供专用工具时不借用其他宿主的字段，不声称已执行终态更新。

## 证据失效

每次只对照该次扫描**开始前**的身份。路径和 HEAD 相同也可能有内容变化。`coveredPaths` 仅作审计。`sourceRound` 记录证据来自哪轮，Decision Closure 沿用原轮次。首轮没有 review 时 `sourceRound: null` 不免除重算。

| 失效时机                                                                                       | 恢复点                                                                                 |
| ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| 复扫前 `run` / `close` 的证据缺必需字段、无法重算或与当前 `baseSha + pathFilter + digest` 不符 | 旧 verdict 作废。重跑 review 并核对新 E2 后才可复扫。                                  |
| 首轮终态复核后重算不等于 E1                                                                    | 扫描和 consult 均已过期。重新取证，同范围重扫。                                        |
| 修后复扫终态重算从 E2 漂移到 E3，包括 `duplicate-only`                                         | 旧 review 也已失效。先恢复覆盖当前代码的 review，再以新证据同范围重扫，不退回首轮 E1。 |

无法恢复则 `UNVERIFIED`，记 `evidence-drift`。不得宣称成功、完成 Goal 或写成功 `RUN`。这是代码证据变化，另有评审协议 hash mismatch 时按 `HUMAN_GATE` 处理。
