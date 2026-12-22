#!/usr/bin/env python3
"""Run the plugin checker against isolated source files and token tables."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("lint_plugin.py")
ROLES = {"roles": {"light": {"primary": "#18665B"}, "dark": {"primary": "#98E5CD"}}}
TOKENS = {
    **ROLES,
    "glass": {"description": "optional roles", "light": {"glass-bg": "transparent"}},
    "type": {"font-family": "system-ui", "font-mono": "monospace", "size": {"sm": "13px"},
             "weight": {"medium": 500}, "line-height": {"body": 1.5}, "tracking": {"normal": "0"}},
    "space": {"2": "8px"}, "radius": {"md": "8px"},
    "motion": {"duration": {"fast": "120ms"}, "easing": {"out": "ease-out"}},
}


def lint(source, tokens=TOKENS, sibling=None):
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        (folder / "plugin.ts").write_text(source)
        if sibling:
            (folder / "other.css").write_text(sibling)
        args = [sys.executable, str(SCRIPT), directory]
        if tokens is not None:
            path = folder / "tokens.json"
            path.write_text(json.dumps(tokens))
            args.extend(["--tokens", str(path)])
        return subprocess.run(args, capture_output=True, text=True)


class PluginVariables(unittest.TestCase):
    def test_shared_tokens_and_file_local_declarations(self):
        result = lint("""
            const css = `
              --label: var(--primary); --columns: 2;
              .item { color: var(--label); padding: var(--space-2); border-radius: var(--radius-md);
                font: var(--font-weight-medium) var(--text-sm)/var(--leading-body) var(--font-sans);
                letter-spacing: var(--tracking-normal); transition: opacity var(--duration-fast) var(--ease-out);
                column-count: var(--columns); }
              code { font-family: var(--font-mono); background: var(--glass-bg) }
            `
        """)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_only_declared_names_count(self):
        result = lint("""
            /* .unused { --ghost: 1; } */
            // .unused { --other: 1; }
            .item { --label: var(--primray); --empty: ; color: var(--label);
              padding: var(--space-3); width: var(--other); opacity: var(--ghost);
              height: var(--empty); border-radius: var(--radius-lg); }
        """, sibling=".item { --other: 4px }")
        self.assertEqual(result.returncode, 1)
        for name in ("primray", "space-3", "other", "ghost", "empty", "radius-lg"):
            self.assertIn("--" + name, result.stdout)
        self.assertNotIn("--label", result.stdout)

    def test_color_and_fallback_checks_still_apply_to_local_variables(self):
        for tokens in (TOKENS, None):
            with self.subTest(with_tokens=tokens is not None):
                result = lint(".item { --ink: #123456; color: var(--ink, var(--primary)); background: rgb(2 3 4); }", tokens)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout.count("写死了色值"), 2)
                self.assertIn("后备色", result.stdout)
                self.assertIn("不通过：3 处", result.stdout)

    def test_optional_sections_do_not_grant_missing_tokens(self):
        result = lint(".item { --ink: var(--primary); color: var(--ink); font-family: var(--font-mono); }", ROLES)
        self.assertEqual(result.returncode, 1)
        self.assertIn("--font-mono", result.stdout)
        self.assertNotIn("--ink", result.stdout)


if __name__ == "__main__":
    unittest.main()
