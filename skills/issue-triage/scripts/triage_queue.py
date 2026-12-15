import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "issue-next" / "scripts"))

import backlog  # noqa: E402

PROCESS_LABELS = sorted(backlog.TRIAGE_LABELS)

PR_QUERY = """query($owner:String!,$name:String!){repository(owner:$owner,name:$name){
  labels(first:100){nodes{name}}
  pullRequests(states:OPEN,first:100,orderBy:{field:UPDATED_AT,direction:ASC}){nodes{number title isDraft
    mergeable headRefOid authorAssociation author{__typename login}
    closingIssuesReferences(first:5){nodes{number title}}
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


def waiting_prs(data: dict, maintainer: str, repo: str) -> list[dict]:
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
        out.append({
            "number": pr["number"], "title": pr["title"], "author": author.get("login"),
            "first_timer": pr["authorAssociation"] in backlog.FIRST_TIMERS,
            "closes": [{"number": i["number"], "title": i["title"]} for i in pr["closingIssuesReferences"]["nodes"]],
            "pushed": pushed[:10], "mergeable": pr["mergeable"],
            "checks": (rollup or {}).get("state") or ("ACTION_REQUIRED" if awaiting else "NONE"),
            "failing": failing(rollup), "awaiting_approval": awaiting,
            "files": [f"{f['path']} +{f['additions']}/-{f['deletions']}" for f in files],
            "touches_tests": any("test" in f["path"] for f in files),
        })
    paths = {}
    for pr in out:
        for f in pr["files"]:
            paths.setdefault(f.split(" ")[0], []).append(pr["number"])
    for pr in out:
        pr["shares_files_with"] = sorted({n for f in pr["files"] for n in paths[f.split(" ")[0]]} - {pr["number"]})
    return out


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
        "repo": repo, "maintainer": maintainer,
        "batch": batch(pages, maintainer, args.size),
        "prs_waiting": waiting_prs(data, maintainer, repo),
        "overdue": overdue(pages, maintainer, now, project.get("overdue_days", 90)),
        "missing_labels": [lbl for lbl in PROCESS_LABELS if lbl not in present],
    }
    sys.stdout.write(json.dumps(summary, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
