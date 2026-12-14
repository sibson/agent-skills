import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

JSCPD = "jscpd@5.4.3"
TIMEOUT = 50
MAX_REPORTED = 5


def repo_root(directory):
    try:
        out = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return Path(out.stdout.strip()).resolve()


def baseline_path(root):
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    digest = hashlib.sha1(str(root).encode()).hexdigest()[:16]
    return cache / "sibson-skills" / "jscpd" / f"{digest}.json"


def run_jscpd(root):
    baseline = baseline_path(root)
    baseline.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as out:
        try:
            done = subprocess.run(
                ["npx", "-y", JSCPD, "--no-tips", "--no-colors", "--changed", "--similarity",
                 "--baseline", str(baseline), "-r", "json", "-o", out, "-s", str(root)],
                cwd=baseline.parent, capture_output=True, text=True, timeout=TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        report = Path(out) / "jscpd-report.json"
        if done.returncode != 0 or not report.exists():
            return None
        return json.loads(report.read_text())


def clones_for(report, rel):
    found = []
    for dup in report.get("duplicates", []):
        if not dup.get("isNew"):
            continue
        a, b = dup["firstFile"], dup["secondFile"]
        if b["name"] == rel and a["name"] != rel:
            a, b = b, a
        if a["name"] == rel:
            found.append((a, b, dup))
    return found


def span(side):
    return f'{side["name"]}:{side["start"]}-{side["end"]}'


def message(clones):
    lines = [f"Duplicate code: {len(clones)} new clone(s) in this edit, found by jscpd."]
    for here, there, dup in clones[:MAX_REPORTED]:
        lines.append(f'- {span(here)} matches {span(there)} ({dup["kind"]}, {dup["lines"]} lines)')
    if len(clones) > MAX_REPORTED:
        lines.append(f"- and {len(clones) - MAX_REPORTED} more")
    lines.append("Reuse or extract the existing code rather than copying it, or say why the copy should stay.")
    return "\n".join(lines)


def main(stdin=sys.stdin, stdout=sys.stdout):
    try:
        event = json.load(stdin)
    except ValueError:
        return 0
    file_path = (event.get("tool_input") or {}).get("file_path")
    if not file_path:
        return 0
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".").resolve()
    path = (project / file_path).resolve()
    root = repo_root(project)
    if root is None or not path.is_relative_to(root):
        return 0
    report = run_jscpd(root)
    if report is None:
        return 0
    clones = clones_for(report, path.relative_to(root).as_posix())
    if not clones:
        return 0
    json.dump({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message(clones)}}, stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
