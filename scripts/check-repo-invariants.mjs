import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const README_EN = "README.md";
const README_ZH = "README.zh-CN.md";

function resolveSymlinkTarget(linkPath) {
  try {
    const stat = fs.lstatSync(linkPath);
    if (!stat.isSymbolicLink()) return null;
    const raw = fs.readlinkSync(linkPath);
    return path.resolve(path.dirname(linkPath), raw);
  } catch {
    return null;
  }
}

function collectFilesRecursive(dirPath, rootDir) {
  const out = [];
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    if (entry.name === ".DS_Store" || entry.name === "__pycache__") continue;
    const full = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      out.push(...collectFilesRecursive(full, rootDir));
    } else if (entry.isFile() || entry.isSymbolicLink()) {
      out.push(path.relative(rootDir, full).split(path.sep).join("/"));
    }
  }
  return out;
}

function listTrackedFiles(repoRoot, subdirs) {
  if (!fs.existsSync(path.join(repoRoot, ".git"))) {
    return subdirs.flatMap((dir) => {
      const full = path.join(repoRoot, dir);
      return fs.existsSync(full) ? collectFilesRecursive(full, repoRoot) : [];
    });
  }
  const out = execFileSync(
    "git",
    [
      "-C",
      repoRoot,
      "ls-files",
      "--cached",
      "--others",
      "--exclude-standard",
      ...subdirs,
    ],
    { encoding: "utf8" },
  );
  return out
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

function checkReadmeDirs(repoRoot, errors) {
  const dirs = ["."];
  for (const parent of ["apps", "packages", "plugins"]) {
    const parentPath = path.join(repoRoot, parent);
    if (!fs.existsSync(parentPath)) continue;
    for (const entry of fs.readdirSync(parentPath, { withFileTypes: true })) {
      if (entry.isDirectory() && !entry.name.startsWith(".")) {
        dirs.push(path.posix.join(parent, entry.name));
      }
    }
  }

  for (const relDir of dirs) {
    const absDir = path.join(repoRoot, relDir);
    const enPath = path.join(absDir, README_EN);
    const zhPath = path.join(absDir, README_ZH);
    const hasEn = fs.existsSync(enPath);
    const hasZh = fs.existsSync(zhPath);
    if (!hasEn && !hasZh) continue;

    const label = relDir === "." ? "仓库根目录" : relDir;
    if (!hasEn || !hasZh) {
      errors.push(
        `${label} 缺少双语配对 README（需要同时维护 README.md 与 README.zh-CN.md）`,
      );
      continue;
    }

    const enContent = fs.readFileSync(enPath, "utf8");
    const zhContent = fs.readFileSync(zhPath, "utf8");
    if (!enContent.includes(README_ZH)) {
      errors.push(`${label}/README.md 缺少指向 README.zh-CN.md 的语言切换链接`);
    }
    if (!zhContent.includes(README_EN)) {
      errors.push(`${label}/README.zh-CN.md 缺少指向 README.md 的语言切换链接`);
    }
  }
}

function checkExportManifest(repoRoot, errors) {
  const manifestPath = path.join(repoRoot, ".export-manifest.json");
  if (!fs.existsSync(manifestPath)) return;

  let manifest;
  try {
    manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  } catch (err) {
    errors.push(`.export-manifest.json 无法解析: ${err.message}`);
    return;
  }

  const managed = Array.isArray(manifest.managed) ? manifest.managed : [];
  for (const dir of managed) {
    if (!fs.existsSync(path.join(repoRoot, dir))) {
      errors.push(
        `.export-manifest.json 声明的受管目录缺失: ${dir}（请从私有源重新导出或更新 manifest）`,
      );
    }
  }

  const files = Array.isArray(manifest.files) ? manifest.files : [];
  const manifestSet = new Set();
  for (const entry of files) {
    if (!entry?.path) continue;
    manifestSet.add(entry.path);
    if (!fs.existsSync(path.join(repoRoot, entry.path))) {
      errors.push(
        `${entry.path} 在 .export-manifest.json 中登记但缺失，请从私有源重新导出`,
      );
    }
  }

  if (managed.length > 0) {
    for (const file of listTrackedFiles(repoRoot, managed)) {
      if (!manifestSet.has(file)) {
        errors.push(
          `${file} 位于受 .export-manifest.json 管理的目录内却未登记；请改回私有源并通过导出更新，不要直接在本地新增`,
        );
      }
    }
  }
}

/** Check repo structural invariants (symlinks, bilingual READMEs, export manifest). */
export function checkRepoInvariants(repoRoot) {
  const errors = [];

  const agentsTarget = resolveSymlinkTarget(path.join(repoRoot, "AGENTS.md"));
  const claudeAbs = path.resolve(repoRoot, "CLAUDE.md");
  if (agentsTarget !== claudeAbs) {
    errors.push(
      "AGENTS.md 必须是链接到 CLAUDE.md 的软链（运行 ln -sfn CLAUDE.md AGENTS.md 修复）",
    );
  }

  const claudeSkillsTarget = resolveSymlinkTarget(
    path.join(repoRoot, ".claude", "skills"),
  );
  const agentsSkillsAbs = path.resolve(repoRoot, ".agents", "skills");
  if (claudeSkillsTarget !== agentsSkillsAbs) {
    errors.push(
      ".claude/skills 必须是链接到 ../.agents/skills 的软链（运行 ln -sfn ../.agents/skills .claude/skills 修复）",
    );
  }

  checkReadmeDirs(repoRoot, errors);
  checkExportManifest(repoRoot, errors);
  checkNoTrackedPycache(repoRoot, errors);
  return errors;
}

function checkNoTrackedPycache(repoRoot, errors) {
  if (!fs.existsSync(path.join(repoRoot, ".git"))) return;
  const out = execFileSync(
    "git",
    [
      "-C",
      repoRoot,
      "ls-files",
      "--cached",
      "--others",
      "--exclude-standard",
      "skills",
      ".agents",
    ],
    { encoding: "utf8" },
  );
  for (const file of out.split("\n")) {
    const trimmed = file.trim();
    if (!trimmed) continue;
    if (trimmed.endsWith(".pyc") || /(^|\/)__pycache__(\/|$)/.test(trimmed)) {
      errors.push(
        `发现 Python 字节码缓存未忽略或被纳入跟踪: ${trimmed}（请用 trash 移除并确认 __pycache__/ 与 *.pyc 已在 .gitignore）`,
      );
    }
  }
}

const isMain =
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const repoRoot = path.resolve(
    process.argv[2] ??
      path.join(path.dirname(fileURLToPath(import.meta.url)), ".."),
  );
  const errors = checkRepoInvariants(repoRoot);
  if (errors.length === 0) {
    console.log("repo invariants OK.");
  } else {
    for (const e of errors) console.error(`- ${e}`);
    process.exitCode = 1;
  }
}
