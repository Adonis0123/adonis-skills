# tokens.json 格式

`scripts/check_tokens.py` 读这份格式。一个文件放完整个设计系统，所有主题共用同一组角色名。

```jsonc
{
  "scales": {                       // 共用色阶，每条浅、深各 12 阶（Radix 式：1–2 背景，3–5 组件底，6–8 边框，9–10 实色，11–12 文字）
    "neutral": { "light": ["#…", …12], "dark": ["#…", …12] },   // 必有
    "amber":   { "light": [...], "dark": [...] }                 // 其他色阶按需加，引用名是 {amber-11}
  },
  "functional": { "success": "#…", "warning": "#…", "danger": "#…", "info": "#…" },  // 引用名 {fn-success}
  "themes": {                       // 每套主题只换界面强调色
    "<主题 id>": {
      "name": "显示名",
      "scale": { "light": [12 阶], "dark": [12 阶] },          // 引用名 {accent-1} … {accent-12}
      "solid": "#…",                // 主按钮底，引用名 {accent-solid}；深浅不同时写 { "light": "#…", "dark": "#…" }
      "solid-foreground": "#…",     // 主按钮字，引用名 {accent-solid-foreground}，同样可分深浅
      "solid-hover": "#006B68",     // 悬停时的底色，引用名 {accent-solid-hover}
      "solid-active": "#005A57"     // 按下时的底色，引用名 {accent-solid-active}
    }
  },
  "roles": {                        // 语义角色，名字用 shadcn 的成对写法
    "light": { "background": "{neutral-2}", "primary": "{accent-solid}", "selected": "color-mix(in srgb, {accent-9} 12%, {card})", … },
    "dark":  { … 同一组键 … }
  },
  "type": { … }, "radius": { … }, "space": { … }, "motion": { … }
}
```

## 引用规则

- `{名字}` 先在色阶、功能色、当前主题里找，找不到再找同一模式下的其他角色（例如 `{card}`）。
- `{accent-*}` 按当前主题解析，所以角色表只写一份，每套主题自动套用。
- `solid-hover` 和 `solid-active` 可写成六位十六进制色值，也可按 `light` 和 `dark` 分开写。没有引用这些状态的旧主题可省略对应字段。
- 半透明叠色只写 `color-mix(in srgb, X p%, Y)`，`Y` 可以是 `transparent`。检查脚本能把这种写法算成实色，再测对比度。

## 插件里的 CSS 变量

`lint_plugin.py --tokens` 按名称核对 `roles`、同模式的 `glass` 和下列基础变量。只有表中实际提供的名称才算已定义。

| tokens.json 字段                     | CSS 变量                      |
| ------------------------------------ | ----------------------------- |
| `type.font-family`、`type.font-mono` | `--font-sans`、`--font-mono`  |
| `type.size`、`type.weight`           | `--text-*`、`--font-weight-*` |
| `type.line-height`、`type.tracking`  | `--leading-*`、`--tracking-*` |
| `space`、`radius`                    | `--space-*`、`--radius-*`     |
| `motion.duration`、`motion.easing`   | `--duration-*`、`--ease-*`    |

脚本也识别同文件的 CSS 自定义属性声明，仍会检查声明中的色值和变量引用。它不推断选择器作用域或运行时赋值。跨文件引用要在实际页面核对。

## 检查脚本测哪些对比度

| 文字                          | 底                               | 最低                                           |
| ----------------------------- | -------------------------------- | ---------------------------------------------- |
| `foreground`                  | `background`、`card`、`selected` | 4.5                                            |
| `muted-foreground`            | `background`、`card`             | 4.5                                            |
| `primary-foreground`          | `primary`                        | 3.0（饱和原色配白字，见 SKILL.md「按钮规则」） |
| `link`                        | `card`                           | 4.5                                            |
| `accent-foreground`           | `accent`                         | 4.5                                            |
| `nav-active-foreground`       | `nav-active` 叠在 `sidebar` 上   | 4.5                                            |
| `warning-text`、`danger-text` | `card`                           | 4.5                                            |
| `subtle-foreground`           | `card`                           | 3.0（只给占位符和提示）                        |

缺这些角色时脚本会报错。不需要某个角色的设计系统，把对应行从脚本的 `PAIRS` 里删掉。
