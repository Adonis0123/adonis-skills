# 飞书提醒

## 先核对范围

`sync --report <file>` 写提醒文本和 `<file>.json`，不会发消息。卡片采用 schema 2.0、蓝色标题、按仓库分组，停留时间长的分支排在前面。只链接可识别主机上本地有 origin 跟踪引用的分支。卡片文件缺失或与报告摘要不符时，脚本退回纯文本。空报告实际不发。

使用本技能的 [scripts/notify.zsh](../scripts/notify.zsh)，把下例的 `<skill-dir>` 换成加载目录。可在报告路径前加 `--config <file>`，与生成报告时的配置保持一致。不要把两条串起来运行。

```bash
zsh "<skill-dir>/scripts/notify.zsh" --dry-run /tmp/worktree-flow.txt
zsh "<skill-dir>/scripts/notify.zsh" /tmp/worktree-flow.txt
```

第一条显示目标和内容，会联网检查应用能否读取群及私聊备用通道，不创建按钮、不发送、不确认送达。第二条才发。只在收件人、内容及可能的备用收件人均获授权时执行。若只允许群发，脚本不能关闭自动私聊，先停下说明。勿回贴凭据、完整群标识、敏感文件路径或未脱敏的调试输出。

## 目标、重试与确认

- 目标来自配置文件，不能用收件人参数或环境变量指定。可选 `"notify": {"chat": "oc_...", "appEnv": "<file>"}`。应用须在群内。凭据文件由脚本运行时读取 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`，可选 `FEISHU_DOMAIN=lark`。不打印或记录值。配置缺失或无效时改走本人私聊。
- 群发需返回 code 0 和 `om_` 开头的消息 ID。带按钮的卡片失败，先去按钮重试群发。仍失败或普通群发失败（含超时）才转本人私聊。超时可能造成重复送达。私聊送达不能报群发成功。
- 本人私聊由 lark-cli 机器人发送。只解析 `lark-cli im +messages-send --dry-run` 的标准输出，要求 `data.api[0].body.receive_id` 等于非空的 `data.context.user_open_id`。验证不了就拒绝。字段按脚本记录的 1.0.100 版本。先试卡片，失败再发文本。全部失败退出 1，不确认送达。
- `sync --changes-only` 生成的非空提醒先记 pending。只有实际发送成功，脚本才运行 `worktree_flow.py ack-reminder --report <file>`，文本摘要必须与待发记录匹配。不要手动提前确认。发送失败下次会重试。已经发出但确认失败时，报告可能再次提醒。
- `notify-plan` 供脚本解析收件人和卡片。`--buttons` 会生成文件，可能执行外部链接命令，不作无副作用预览。

## 按钮和点击后的工作

- 合法的 `notify.callbackButton`（如 `worktree_orca`）优先于 `notify.launchLink`。每仓两个回调按钮「Orca · agy」（主按钮）和「Orca · Claude」。值只有 `{"wa":"<key>","task":"<stem>","agent":"antigravity"}`，另一个 agent 为 `claude`。仓库和提示保存在同目录的 `<stem>.json`。群应用处理回调，私聊不带回调按钮。Hermes 的 work-assistant 插件由 `wa_core/orca_buttons.py` 使用 `worktree_prompt_dir` 和 `orca_launch_cmd`，点击后直接启动，无需浏览器。
- `notify.launchLink` 接受命令列表或按 shell 规则拆分的字符串。实际发送时按仓库调用 `<command> --repo <main-worktree> --prompt-file <file> --title "<repo> worktree 收尾" --ttl-days 7 --json`。返回含 HTTP(S) `url` 的 JSON 才加「在 Orca 处理」链接按钮，命令缺失或失败仍保留普通卡片。提示文件在 `$XDG_STATE_HOME/worktree-flow/prompts/`，生成时清除超过 8 天的提示及配套 JSON。
- 处理偏离主干的提示时，先用 `orca worktree ps` 排除仍在用的会话，检查未提交和未跟踪改动。有占用或改动就停报。目标分支被占时核实 `landed` 并给出 `remove` 预演，等用户确认。检查通过后，在主目录执行 `git switch <目标分支>`，再执行 `git pull --ff-only`（远端没有超前就跳过）。用 `landed` 核实原分支，报告主目录当前分支。
- 超期分支按仓库一次用 `landed` 逐个核实，说明建议合入还差什么或建议放弃的原因。等用户决定，不能自行合并、推送或删除。
