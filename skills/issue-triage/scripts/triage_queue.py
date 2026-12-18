import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "issue-next" / "scripts"))

import backlog  # noqa: E402

PROCESS_LABELS = sorted(backlog.TRIAGE_LABELS)

PR_QUERY = """query($owner:String!,$name:String!){repository(owner:$owner,name:$name){
  labels(first:100){nodes{name}}
  pullRequests(states:OPEN,first:100,orderBy:{field:UPDATED_AT,direction:ASC}){nodes{number title isDraft
    body mergeable headRefOid authorAssociation author{__typename login} createdAt
    closingIssuesReferences(first:5){nodes{number title body createdAt author{login} labels(first:20){nodes{name}}
      comments(last:3){nodes{author{login} createdAt body}}}}
    files(first:100){nodes{path additions deletions}}
    commits(last:1){nodes{commit{committedDate statusCheckRollup{state
      contexts(first:50){nodes{__typename ... on CheckRun{name conclusion detailsUrl}
        ... on StatusContext{context state targetUrl}}}}}}}
    comments(last:20){nodes{author{login} createdAt}}
    reviews(last:20){nodes{author{login} submittedAt}}}}}}"""


def when(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def batch(pages: list[dict], maintainer: str, size: int) -> list[dict]:
    issues = [n for p in pages for n in p["data"]["repository"]["issues"]["nodes"]]
    picked = sorted((i for i in issues if backlog.untriaged(i, maintainer)), key=lambda i: i["updatedAt"])
    return [{"number": i["number"], "title": i["title"], "labels": sorted(backlog.labels(i)),
             "updated": i["updatedAt"][:10]} for i in picked[:size]]


def overdue(pages: list[dict], maintainer: str, now: datetime, days: int) -> list[dict]:
    cutoff = now - timedelta(days=days)
    out = []
    for p in pages:
        for i in p["data"]["repository"]["issues"]["nodes"]:
            if "tracking" in backlog.labels(i) or not backlog.quiet(i, maintainer, cutoff):
                continue
            c = backlog.newest_comment(i)
            out.append({"number": i["number"], "title": i["title"], "labels": sorted(backlog.labels(i)),
                        "days": (now - when(c["createdAt"])).days,
                        "question": c["body"].strip().splitlines()[-1][:200]})
    return out


def failing(rollup: dict | None) -> list[dict]:
    out = []
    for c in ((rollup or {}).get("contexts") or {}).get("nodes") or []:
        if c["__typename"] == "CheckRun" and c.get("conclusion") in ("FAILURE", "TIMED_OUT", "CANCELLED"):
            out.append({"name": c["name"], "url": c.get("detailsUrl")})
        elif c["__typename"] == "StatusContext" and c.get("state") in ("FAILURE", "ERROR"):
            out.append({"name": c["context"], "url": c.get("targetUrl")})
    return out


FAILED_TEST = re.compile(r"(?:^|\s)(?:FAIL|ERROR): (test\w*) \(([\w.]+)\)|FAILED ([\w/.]+::[\w:\[\]-]+)")


def failed_tests(log: str) -> list[str]:
    names = []
    for m in FAILED_TEST.finditer(log):
        test, where = m.group(1), m.group(2)
        if not test:
            name = m.group(3)
        elif where.endswith(f".{test}"):
            name = where
        else:
            name = f"{where}.{test}"
        if name not in names:
            names.append(name)
    return names


def job_failures(repo: str, url: str | None) -> list[str]:
    m = re.search(r"/job/(\d+)", url or "")
    if not m:
        return []
    try:
        return failed_tests(backlog.gh("run", "view", "--repo", repo, "--job", m.group(1), "--log-failed"))
    except subprocess.CalledProcessError:
        return []


DRIVE_BY_HOURS = 48
ACTIVITY_DAYS = 7


def author_activity(login: str, now: datetime) -> dict:
    since = (now - timedelta(days=ACTIVITY_DAYS)).date().isoformat()
    try:
        found = json.loads(backlog.gh("search", "prs", "--author", login, "--created", f">={since}",
                                      "--limit", "300", "--json", "repository") or "[]")
    except subprocess.CalledProcessError:
        return {"days": ACTIVITY_DAYS, "prs": None, "repos": None}
    return {"days": ACTIVITY_DAYS, "prs": len(found),
            "repos": len({p["repository"]["nameWithOwner"] for p in found})}


OPEN_TO_OUTSIDERS = {"help wanted", "good first issue"}


def issue_labels(i: dict) -> set[str]:
    return {lbl["name"] for lbl in i["labels"]["nodes"]}


def follow_up(pr: dict, maintainer: str) -> dict:
    issues = pr["closingIssuesReferences"]["nodes"]
    own = [i for i in issues if (i.get("author") or {}).get("login") == maintainer]
    maintainer_only = [i for i in own if not issue_labels(i) & OPEN_TO_OUTSIDERS]
    hours = [(when(pr["createdAt"]) - when(i["createdAt"])).total_seconds() / 3600
             for i in issues if pr.get("createdAt")]
    soonest = round(min(hours), 1) if hours else None
    return {"no_linked_issue": not issues,
            "cited_issues": sorted({int(n) for n in re.findall(r"#(\d{1,9})\b",f"{pr['title']} {pr.get('body') or ''}")}),
            "on_maintainer_issue": [i["number"] for i in own],
            "on_maintainer_only_issue": [i["number"] for i in maintainer_only], "hours_after_issue": soonest,
            "drive_by": bool(maintainer_only) and soonest is not None and soonest <= DRIVE_BY_HOURS,
            "unaccepted_feature": [i["number"] for i in issues
                                   if "enhancement" in issue_labels(i) and "accepted" not in issue_labels(i)]}


def closed_issue(i: dict) -> dict:
    return {"number": i["number"], "title": i["title"], "opened": i["createdAt"][:10],
            "author": (i.get("author") or {}).get("login"),
            "labels": sorted(lbl["name"] for lbl in i["labels"]["nodes"]), "body": (i["body"] or "")[:2500],
            "comments": [{"author": (c["author"] or {}).get("login"), "date": c["createdAt"][:10],
                          "body": c["body"][:1500]} for c in i["comments"]["nodes"]]}


DIFF_LINES = 600
DIFF_LINE_CHARS = 300
DIFF_CHARS = 40000


def cap_diff(text: str) -> dict:
    kept, size, truncated = [], 0, False
    for i, line in enumerate(text.splitlines()):
        if i >= DIFF_LINES or size >= DIFF_CHARS:
            truncated = True
            break
        if len(line) > DIFF_LINE_CHARS:
            line, truncated = line[:DIFF_LINE_CHARS] + " [line cut]", True
        kept.append(line)
        size += len(line) + 1
    return {"diff": "\n".join(kept), "diff_truncated": truncated}


def diff(repo: str, number: int) -> dict:
    try:
        return cap_diff(backlog.gh("pr", "diff", str(number), "--repo", repo))
    except subprocess.CalledProcessError:
        return {"diff": None, "diff_truncated": False}


def waiting_prs(data: dict, maintainer: str, repo: str, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    out = []
    for pr in data["pullRequests"]["nodes"]:
        author = pr["author"] or {}
        if pr["isDraft"] or author.get("__typename") == "Bot" or author.get("login") == maintainer:
            continue
        commit = pr["commits"]["nodes"][-1]["commit"] if pr["commits"]["nodes"] else {}
        pushed = commit.get("committedDate", "")
        replies = [n.get("createdAt") or n.get("submittedAt") or "" for key in ("comments", "reviews")
                   for n in pr[key]["nodes"] if (n.get("author") or {}).get("login") == maintainer]
        if any(r > pushed for r in replies):
            continue
        rollup = commit.get("statusCheckRollup")
        awaiting = []
        if rollup is None:
            runs = backlog.gh("run", "list", "--repo", repo, "--commit", pr["headRefOid"],
                              "--status", "action_required", "--json", "name")
            awaiting = [r["name"] for r in json.loads(runs or "[]")]
        files = pr["files"]["nodes"]
        fails = failing(rollup)
        out.append({
            "number": pr["number"], "title": pr["title"], "author": author.get("login"),
            "first_timer": pr["authorAssociation"] in backlog.FIRST_TIMERS,
            "opened": (pr.get("createdAt") or "")[:10], "body": (pr.get("body") or "")[:2500],
            "closes": [closed_issue(i) for i in pr["closingIssuesReferences"]["nodes"]],
            **follow_up(pr, maintainer),
            "author_activity": author_activity(author.get("login"), now),
            "pushed": pushed[:10], "mergeable": pr["mergeable"],
            "checks": (rollup or {}).get("state") or ("ACTION_REQUIRED" if awaiting else "NONE"),
            "failing": fails, "failed_tests": job_failures(repo, fails[0]["url"]) if fails else [],
            "awaiting_approval": awaiting,
            "files": [f"{f['path']} +{f['additions']}/-{f['deletions']}" for f in files],
            "touches_tests": any("test" in f["path"] for f in files),
            **diff(repo, pr["number"]),
        })
    paths = {}
    for pr in out:
        for f in pr["files"]:
            paths.setdefault(f.split(" ")[0], []).append(pr["number"])
    for pr in out:
        pr["shares_files_with"] = sorted({n for f in pr["files"] for n in paths[f.split(" ")[0]]} - {pr["number"]})
    return out


def pr_limit(repo: str) -> dict:
    try:
        cap = json.loads(backlog.gh("api", f"repos/{repo}/interaction-limits/pulls/creation-cap") or "{}")
    except subprocess.CalledProcessError:
        return {"enabled": None}
    return {"enabled": bool(cap.get("enabled")), "max_open_pull_requests": cap.get("max_open_pull_requests"),
            "include_drafts": cap.get("include_drafts")}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="triage_queue.py")
    p.add_argument("--project", type=Path, default=Path(".claude/issue-triage.md"))
    p.add_argument("--size", type=int, default=5)
    args = p.parse_args(argv)
    if not args.project.exists():
        p.error(f"{args.project} not found: run from the repo root")
    project = backlog.read_project(args.project)
    repo, maintainer = project.get("repo"), project.get("maintainer")
    if not repo or not maintainer:
        p.error(f"{args.project} names no repo slug or maintainer login")
    owner, name = repo.split("/", 1)

    pages = backlog.gather(repo)
    data = json.loads(backlog.gh("api", "graphql", "-f", f"query={PR_QUERY}",
                                 "-f", f"owner={owner}", "-f", f"name={name}"))["data"]["repository"]
    now = datetime.now(timezone.utc)
    present = {lbl["name"] for lbl in data["labels"]["nodes"]}
    summary = {
        "repo": repo, "maintainer": maintainer, "session_name": project.get("session_name"),
        "batch": batch(pages, maintainer, args.size),
        "prs_waiting": waiting_prs(data, maintainer, repo, now),
        "overdue": overdue(pages, maintainer, now, project.get("overdue_days", 90)),
        "missing_labels": [lbl for lbl in PROCESS_LABELS if lbl not in present],
        "pr_limit": pr_limit(repo),
    }
    sys.stdout.write(json.dumps(summary, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
