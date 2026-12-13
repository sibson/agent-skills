import argparse
import json
import subprocess
import sys
from pathlib import Path

import store

QUERY = """
query($owner: String!, $name: String!, $states: [IssueState!], $since: DateTime, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issues(first: 50, after: $cursor, states: $states, filterBy: {since: $since}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number createdAt closedAt stateReason
        comments(first: 100) { nodes { createdAt } }
        timelineItems(itemTypes: [CLOSED_EVENT], last: 1) {
          nodes { ... on ClosedEvent { closer {
            __typename
            ... on PullRequest { createdAt mergedAt merged author { login } }
            ... on Commit { authoredDate }
          } } }
        }
      }
    }
  }
}
"""


def _normalise(node: dict) -> dict:
    events = node["timelineItems"]["nodes"]
    raw = events[-1].get("closer") if events else None
    closer = None
    if raw and raw["__typename"] == "PullRequest":
        closer = {"type": "PullRequest", "createdAt": raw["createdAt"], "mergedAt": raw["mergedAt"],
                  "merged": raw["merged"], "author": (raw.get("author") or {}).get("login")}
    elif raw and raw["__typename"] == "Commit":
        closer = {"type": "Commit", "authoredDate": raw["authoredDate"]}
    return {"number": node["number"], "createdAt": node["createdAt"], "closedAt": node["closedAt"],
            "stateReason": node["stateReason"],
            "comments": [c["createdAt"] for c in node["comments"]["nodes"]], "closer": closer}


def _query(repo: str, states: str, since: str | None) -> list[dict]:
    owner, name = repo.split("/", 1)
    out, cursor = [], None
    while True:
        cmd = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}",
               "-f", f"name={name}", "-f", f"states={states}"]
        if since:
            cmd += ["-f", f"since={since}T00:00:00Z"]
        if cursor:
            cmd += ["-f", f"cursor={cursor}"]
        page = json.loads(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout)
        issues = page["data"]["repository"]["issues"]
        out += [_normalise(n) for n in issues["nodes"]]
        if not issues["pageInfo"]["hasNextPage"]:
            return out
        cursor = issues["pageInfo"]["endCursor"]


def fetch_issues(repo: str, since: str) -> list[dict]:
    return _query(repo, "OPEN", None) + _query(repo, "CLOSED", since)


def pick_time(issue: dict, maintainer: str) -> str | None:
    closer = issue.get("closer")
    if issue.get("stateReason") != "COMPLETED" or not closer:
        return None
    if closer["type"] == "Commit":
        return closer["authoredDate"]
    if not closer.get("merged"):
        return None
    return closer["createdAt"] if closer.get("author") == maintainer else closer["mergedAt"]


def open_at(issues: list[dict], t: str, exclude: int | None = None) -> list[dict]:
    return [i for i in issues
            if i["number"] != exclude and i["createdAt"] < t
            and (i["closedAt"] is None or i["closedAt"] > t)]


def state_key(issue: dict, t: str) -> str:
    seen = [c for c in issue["comments"] if c < t] or [issue["createdAt"]]
    return f"{issue['number']}@{max(seen)[:10]}"


def worklist(issues: list[dict], store_data: dict, since: str, maintainer: str) -> dict:
    picks, to_score, queued = [], [], set(store_data["backfill"])

    def queue(issue, key, t):
        if key not in queued:
            queued.add(key)
            to_score.append({"key": key, "number": issue["number"], "as_of": key.split("@", 1)[1],
                             "before": t})

    timed = [(pick_time(i, maintainer), i) for i in issues]
    for t, issue in sorted(((t, i) for t, i in timed if t and t[:10] >= since), key=lambda x: x[0]):
        key = state_key(issue, t)
        queue(issue, key, t)
        candidates = []
        for other in open_at(issues, t, exclude=issue["number"]):
            okey = state_key(other, t)
            queue(other, okey, t)
            candidates.append({"number": other["number"], "key": okey})
        picks.append({"pick": issue["number"], "pick_time": t, "key": key, "candidates": candidates})
    return {"picks": picks, "to_score": to_score}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="backfill.py")
    p.add_argument("--repo", required=True)
    p.add_argument("--root", type=Path, default=store.DEFAULT_ROOT)
    p.add_argument("--since", default="2026-09-01")
    p.add_argument("--maintainer")
    p.add_argument("--issues", type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("worklist")
    args = p.parse_args(argv)

    maintainer = args.maintainer or args.repo.split("/", 1)[0]
    path = store.store_path(args.repo, args.root)
    issues = json.loads(args.issues.read_text()) if args.issues else fetch_issues(args.repo, args.since)
    try:
        with store.update(path) as data:
            wl = worklist(issues, data, args.since, maintainer)
            data["picks"] = wl["picks"]
    except store.StoreError as e:
        sys.stderr.write(f"backfill.py: {e}\n")
        return 1
    print(json.dumps(wl, indent=1))
    sys.stderr.write(f"{len(wl['picks'])} picks, {len(wl['to_score'])} issue states to score\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
