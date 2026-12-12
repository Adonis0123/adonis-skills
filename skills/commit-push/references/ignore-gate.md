# Ignore vs Commit

Classify candidates before staging. Never substitute different files for a named scope.

- **Templates first.** `.env.example` and `.env*.example` can be included if in scope and free of real credentials. Exclude other untracked `.env` and `.env.*` files without displaying their contents.
- **Exclude** untracked secrets, dependencies (`node_modules/`, virtual environments), local build/cache output (`.next/`, `dist/`, `coverage/`, `.turbo/`, `*.log`), `.DS_Store` and other local noise. An excluded file alone need not block safe work.
- **Inspect** source, tests, docs, shared config, `.gitignore`, tracked lockfiles and generated files the repo versions by convention.
- **Ask** about large binaries, media, IDE folders (`.vscode/`, `.idea/`) or uncertain generated files. Stop for suspected credentials, cookies, private keys, certificates or private data in selected content. For a tracked secret or local-only path, stop, warn and suggest `git rm --cached -- <path>` with a matching ignore rule. Never do it automatically.

If changes are already staged, classify only. Leave the index and `.gitignore` intact. Stop on unsafe files or unresolved questions. Otherwise return to staged review.

## Empty index

Select the named files, one clear remaining file, or a related set from this turn with no unrelated candidates. For ambiguous or mixed work, ask which paths to include or split and suggest exact `git add -- <path>` commands. If nothing remains, report and stop.

If a pattern is missing, append the narrowest relevant rule to `.gitignore` only within the authorized change. Preserve example templates and recheck `git status --short -uall`. For a strict file list or unrelated edits to `.gitignore`, suggest the rule instead. Include a related fix in the same commit. Suggest a separate `chore` for independent cleanup.

Inspect `git diff -- <path>...` for tracked edits and check untracked file types and contents safely. Stage only exact reviewed paths with `git add -- <path>...`. For names with pathspec metacharacters use `git --literal-pathspecs` before both subcommands. Even “all” requires reviewing each path. Avoid `git add .` and `git add -A`. Stop on add failure.

## Report exclusions

Report every exclusion in the same turn, including on early stops. Give the path or pattern, reason, staging state and any `.gitignore` change. Omit this section only if nothing was excluded and `.gitignore` did not change.
