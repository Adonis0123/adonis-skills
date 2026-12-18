#!/usr/bin/env python3
"""Read-only audit of GitHub repositories: metadata, files and security settings.

Exit codes: 0 audit finished (gaps or not), 1 some checks are unknown, 2 could not start.
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

LOCKFILES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
    "bun.lockb",
    "Package.resolved",
    "Cargo.lock",
    "go.sum",
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "Gemfile.lock",
}
FIELDS = (
    "name,owner,description,homepageUrl,repositoryTopics,licenseInfo,"
    "visibility,isEmpty,latestRelease,usesCustomOpenGraphImage"
)


def gh(*args):
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return 124, "", "gh timed out after 60 s"
    return p.returncode, p.stdout, p.stderr.strip()


def api(path):
    """Return (HTTP status, parsed body); status 0 means no HTTP answer."""
    code, out, err = gh("api", path)
    if code == 0:
        return 200, json.loads(out) if out.strip() else None
    m = re.search(r"HTTP (\d{3})", err)
    return int(m.group(1)) if m else 0, None


def audit(repo, check_zh_readme=False):
    full = f"{repo['owner']['login']}/{repo['name']}"
    must, consider, unknown = [], [], []
    profile = repo["name"].lower() == repo["owner"]["login"].lower()
    public = repo["visibility"] == "PUBLIC"

    if not repo["description"]:
        must.append("description")
    if not repo["repositoryTopics"] and not profile:
        must.append("topics")

    names = set()
    if repo["isEmpty"]:
        must.append("content (empty repo)")
    else:
        status, body = api(f"repos/{full}/contents")
        if status == 200:
            names = {f["name"] for f in body}
            lower = {n.lower() for n in names}
            # GitHub also accepts README and LICENSE under .github/ and docs/
            status, _ = api(f"repos/{full}/readme")
            if status == 404:
                must.append("README")
            elif status != 200:
                unknown.append("README")
            if check_zh_readme and "readme.zh-cn.md" not in lower and not profile:
                consider.append("README.zh-CN.md")
        else:
            unknown.append("files")
        lic = repo["licenseInfo"]
        if not lic:
            must.append("LICENSE")
        elif lic["key"] == "other":
            consider.append("LICENSE not recognized by GitHub")

    status, info = api(f"repos/{full}")
    if status != 200:
        unknown.append("repo settings")
    sec = (info or {}).get("security_and_analysis")
    admin = (info or {}).get("permissions", {}).get("admin", False)
    if public:
        for key, label in (
            ("secret_scanning", "secret scanning"),
            ("secret_scanning_push_protection", "push protection"),
        ):
            if not sec or key not in sec:
                unknown.append(label)
            elif sec[key]["status"] != "enabled":
                must.append(label)
        status, body = api(f"repos/{full}/private-vulnerability-reporting")
        if status != 200:
            unknown.append("private vulnerability reporting")
        elif not body["enabled"]:
            consider.append("private vulnerability reporting")
    if names & LOCKFILES:
        # 204 = on; 404 = off for an admin, but also what everyone else gets
        status, _ = api(f"repos/{full}/vulnerability-alerts")
        if status == 404 and admin:
            consider.append("Dependabot alerts")
        elif status != 200:
            unknown.append("Dependabot alerts")

    if info and info.get("has_pages") and not repo["homepageUrl"]:
        consider.append("homepage (Pages site exists)")
    if not repo["usesCustomOpenGraphImage"] and not profile:
        consider.append("social preview")
    return {
        "repo": full,
        "visibility": repo["visibility"].lower(),
        "must": must,
        "consider": consider,
        "unknown": unknown,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--owner", help="default: the logged-in gh account")
    ap.add_argument("--repo", help="<name> or <owner>/<name>; private repos work too")
    ap.add_argument(
        "--check-zh-readme",
        action="store_true",
        help="flag missing README.zh-CN.md under consider for non-profile repos",
    )
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    try:
        owner = a.owner
        if not owner and not (a.repo and "/" in a.repo):
            code, out, err = gh("api", "user", "--jq", ".login")
            if code:
                print(
                    f"gh is not usable: {err}\nFix: run `gh auth login`.",
                    file=sys.stderr,
                )
                return 2
            owner = out.strip()
        if a.repo:
            target = a.repo if "/" in a.repo else f"{owner}/{a.repo}"
            code, out, err = gh("repo", "view", target, "--json", FIELDS)
        else:
            code, out, err = gh(
                "repo",
                "list",
                owner,
                "--visibility",
                "public",
                "--source",
                "--no-archived",
                "--limit",
                "1000",
                "--json",
                FIELDS,
            )
    except FileNotFoundError:
        print(
            "gh not found. Fix: install GitHub CLI, https://cli.github.com",
            file=sys.stderr,
        )
        return 2
    if code:
        print(f"Could not read repositories: {err}", file=sys.stderr)
        return 2
    repos = json.loads(out)
    repos = repos if isinstance(repos, list) else [repos]

    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(lambda r: audit(r, check_zh_readme=a.check_zh_readme), repos))
    rows.sort(key=lambda r: (-len(r["must"]), r["repo"].lower()))

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            print(f"{r['repo']} ({r['visibility']})")
            for k in ("must", "consider", "unknown"):
                if r[k]:
                    print(f"  {k}: {', '.join(r[k])}")
        print(
            f"\n{len(rows)} repos, {sum(bool(r['must']) for r in rows)} with must gaps, "
            f"{sum(bool(r['unknown']) for r in rows)} with unknown checks"
        )
    return 1 if any(r["unknown"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
