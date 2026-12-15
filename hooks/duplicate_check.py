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


class CheckFailed(Exception):
    pass


def run(cmd, what, timeout, **kwargs):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kwargs)
    except FileNotFoundError:
        raise CheckFailed(f"{cmd[0]} is not installed")
    except subprocess.TimeoutExpired:
        raise CheckFailed(f"{what} ran past {timeout}s")
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()[-3:]
        raise CheckFailed(f"{what} exited {done.returncode}: {' / '.join(detail) or 'no output'}")
    return done


def repo_root(directory):
    done = run(["git", "-C", str(directory), "rev-parse", "--show-toplevel"], "git rev-parse", 10)
    return Path(done.stdout.strip()).resolve()


def baseline_path(root):
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    digest = hashlib.sha1(str(root).encode()).hexdigest()[:16]
    return cache / "sibson-skills" / "jscpd" / f"{digest}.json"


def run_jscpd(root):
    baseline = baseline_path(root)
    baseline.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as out:
        run(["npx", "-y", JSCPD, "--no-tips", "--no-colors", "--changed", "--similarity",
             "--baseline", str(baseline), "-r", "json", "-o", out, "-s", str(root)],
            "jscpd", TIMEOUT, cwd=baseline.parent)
        report = Path(out) / "jscpd-report.json"
        if not report.exists():
            raise CheckFailed("jscpd wrote no report")
        return json.loads(report.read_text())


def clones_for(report, rel):
    found = []
    for dup in report["duplicates"]:
        if not dup["isNew"]:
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


def context(text):
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


def failure(reason):
    text = f"Duplicate-code check did not run for this edit: {reason}"
    return {"systemMessage": text, **context(text + ". Tell the user; the edit itself went through.")}


def check(event):
    file_path = event["tool_input"]["file_path"]
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event["cwd"]).resolve()
    path = (project / file_path).resolve()
    root = repo_root(project)
    if not path.is_relative_to(root):
        return None
    clones = clones_for(run_jscpd(root), path.relative_to(root).as_posix())
    return context(message(clones)) if clones else None


def main(stdin=sys.stdin, stdout=sys.stdout):
    try:
        result = check(json.load(stdin))
    except CheckFailed as e:
        result = failure(str(e))
    except Exception as e:
        result = failure(f"{type(e).__name__}: {e}")
    if result:
        json.dump(result, stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
