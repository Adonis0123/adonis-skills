#!/usr/bin/env python3
"""检查插件是否写死颜色、使用 var() 后备色或引用未定义的 CSS 变量。

  python3 lint_plugin.py <插件目录或文件> [--tokens <tokens.json>]

传入 --tokens 时核对语义角色、基础变量和同文件的 CSS 声明。只检查名称，不推断选择器作用域。
有问题时逐条输出“文件:行 — 问题 — 改法”并退出 1。同一行写 design-system-ignore 可跳过（写明原因）。
"""
import json
import re
import sys
from pathlib import Path

EXTS = {".css", ".scss", ".less", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", ".svelte", ".html"}
SKIP_DIRS = {"node_modules", "dist", "build", ".git", ".next", "coverage", "generated"}
COLOR = re.compile(
    r"(?<![\w&/-])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b(?![\w-])"
    r"|\b(?:rgba?|hsla?|oklch|oklab|lab|lch)\(\s*[\d.]"
)
VAR = re.compile(r"var\(\s*--([A-Za-z0-9_-]+)\s*(,)?")
DECL = re.compile(r"(?:^|[;{])\s*--([A-Za-z0-9_-]+)\s*:\s*(?=[^\s;{}])", re.M)
IGNORE = "design-system-ignore"


def token_names(tokens):
    """Match the custom properties emitted by the design system's CSS generator."""
    names = {name for roles in tokens["roles"].values() for name in roles}
    for mode in tokens["roles"]:
        names.update(tokens.get("glass", {}).get(mode, {}))
    typography = tokens.get("type", {})
    motion = tokens.get("motion", {})
    for key, name in (("font-family", "font-sans"), ("font-mono", "font-mono")):
        if key in typography:
            names.add(name)
    for group, key, prefix in (
        (typography, "size", "text"), (typography, "weight", "font-weight"),
        (typography, "line-height", "leading"), (typography, "tracking", "tracking"),
        (tokens, "space", "space"), (tokens, "radius", "radius"),
        (motion, "duration", "duration"), (motion, "easing", "ease"),
    ):
        values = group.get(key)
        if isinstance(values, dict):
            names.update(f"{prefix}-{suffix}" for suffix in values)
    return names


def files(target):
    if target.is_file():
        yield target
        return
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.suffix in EXTS and not SKIP_DIRS.intersection(p.parts) and not p.name.endswith((".test.ts", ".spec.ts")):
            yield p


def main():
    args = sys.argv[1:]
    if not args or args[0].startswith("--"):
        sys.exit("用法：python3 lint_plugin.py <插件目录或文件> [--tokens <tokens.json>]")
    target = Path(args[0])
    shared = None
    if "--tokens" in args:
        tokens = json.loads(Path(args[args.index("--tokens") + 1]).read_text())
        shared = token_names(tokens)
    problems = []
    for f in files(target):
        source = f.read_text(errors="ignore")
        if shared is not None:
            declarations = re.sub(r"/\*.*?\*/|^[ \t]*//[^\n]*", " ", source, flags=re.S | re.M)
            known = shared.union(DECL.findall(declarations))
        for n, line in enumerate(source.splitlines(), 1):
            if IGNORE in line:
                continue
            for m in COLOR.finditer(line):
                problems.append(f"{f}:{n} — 写死了色值 {m.group(0).rstrip('( ')} — 换成语义角色 var(--<角色>)；确实要固定（如 logo）就在行尾注释 {IGNORE} 并写原因")
            for m in VAR.finditer(line):
                name = m.group(1)
                if m.group(2):
                    problems.append(f"{f}:{n} — var(--{name}, …) 带了后备色 — 删掉逗号后的值，让漏接主题时显眼地坏掉")
                if shared is not None and name not in known:
                    problems.append(f"{f}:{n} — 未定义变量 --{name} — 核对 tokens.json 中的角色、基础变量或本文件的 CSS 声明")
    if problems:
        print("\n".join(problems))
        print(f"\n不通过：{len(problems)} 处。脚本只定位候选，logo、插画、截图里的颜色逐条判断。")
        sys.exit(1)
    print(f"通过：{target} 没有写死的色值、后备色" + ("或未定义的变量" if shared is not None else ""))


if __name__ == "__main__":
    main()
