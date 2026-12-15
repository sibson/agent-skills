import argparse
import fcntl
import hashlib
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

DEFAULT_ROOT = Path.home() / ".claude" / "issue-next"
SCORE_FIELDS = ("urgency", "impact", "uncertainty")


class StoreError(Exception):
    pass


def store_path(repo: str, root: Path) -> Path:
    owner, name = repo.split("/", 1)
    return Path(root) / f"{owner}-{name}.json"


def empty() -> dict:
    return {"version": 1, "items": {}, "backfill": {}, "picks": [], "log": []}


def load(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        return empty()
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise StoreError(f"{path}: not valid JSON ({e}); fix or remove it") from e
    for key, value in empty().items():
        data.setdefault(key, value)
    return data


def save(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def lock_path(path: Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ".lock")


@contextmanager
def update(path: Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path(path), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(path)
        yield data
        save(path, data)


def fingerprint(*parts: str | None) -> str:
    raw = "\0".join(p or "" for p in parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _last_id(node: dict, key: str) -> str | None:
    nodes = (node.get(key) or {}).get("nodes") or []
    return nodes[-1]["id"] if nodes else None


def issue_fingerprint(node: dict) -> str:
    labels = ",".join(sorted(lbl["name"] for lbl in node["labels"]["nodes"]))
    prs = (node.get("closedByPullRequestsReferences") or {}).get("nodes") or []
    pr_state = ",".join(f"{p['number']}:{p['state']}" for p in sorted(prs, key=lambda p: p["number"]))
    return fingerprint(labels, (node.get("milestone") or {}).get("title"), node.get("lastEditedAt"),
                       _last_id(node, "comments"), pr_state)


def pr_fingerprint(node: dict) -> str:
    commits = (node.get("commits") or {}).get("nodes") or []
    rollup = commits[-1]["commit"].get("statusCheckRollup") if commits else None
    return fingerprint("PR", node.get("headRefOid"), (rollup or {}).get("state"), node.get("lastEditedAt"),
                       _last_id(node, "comments"), _last_id(node, "reviews"))


def needs_scoring(store: dict, current: dict[str, str]) -> list[str]:
    items = store["items"]
    stale = [n for n, fp in current.items() if items.get(n, {}).get("fingerprint") != fp]
    return sorted(stale, key=int)


def prune(store: dict, open_numbers: set[str]) -> None:
    for n in [n for n in store["items"] if n not in open_numbers]:
        del store["items"][n]


def import_scores(store: dict, scores: list[dict], fingerprints: dict[str, str] | None = None) -> None:
    for s in scores:
        for field in SCORE_FIELDS:
            v = s.get(field)
            if not isinstance(v, int) or not 1 <= v <= 5:
                raise StoreError(f"#{s.get('number')}: {field}={v!r} is not an integer 1-5")
        if fingerprints is not None and not s.get("as_of") and str(s["number"]) not in fingerprints:
            raise StoreError(f"#{s['number']}: not in the fingerprints file; it is not a ranked item")
    for s in scores:
        number = str(s["number"])
        entry = {f: s[f] for f in SCORE_FIELDS}
        entry["reason"] = s.get("reason", "")
        entry["fingerprint"] = s.get("fingerprint") or (fingerprints or {}).get(number, "")
        if s.get("as_of"):
            store["backfill"][f"{number}@{s['as_of']}"] = entry
        else:
            store["items"][number] = entry


def record_pick(store: dict, number: str) -> None:
    if not store["log"]:
        raise StoreError("no /issue-next run logged yet; nothing to record a pick against")
    latest = store["log"][-1]
    shown = {str(s["number"]) for s in latest["shown"]}
    if str(number) not in shown:
        raise StoreError(f"#{number} was not in the last list shown ({', '.join(sorted(shown, key=int))})")
    latest["picked"] = str(number)


def gathered(pages: list[dict]) -> dict[str, tuple[str, str]]:
    out = {}
    for page in pages:
        repo = page["data"]["repository"]
        for node in repo.get("issues", {}).get("nodes", []):
            out[str(node["number"])] = (node["updatedAt"], issue_fingerprint(node))
        for node in repo.get("pullRequests", {}).get("nodes", []):
            out[str(node["number"])] = (node["updatedAt"], pr_fingerprint(node))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="store.py")
    p.add_argument("--repo", required=True)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stale").add_argument("file", type=Path)
    imp = sub.add_parser("import")
    imp.add_argument("file", type=Path)
    imp.add_argument("--fingerprints", type=Path)
    sub.add_parser("prune").add_argument("numbers", nargs="*")
    sub.add_parser("pick").add_argument("number")
    fp = sub.add_parser("fingerprints")
    fp.add_argument("file", type=Path)
    fp.add_argument("--only", required=True)
    fp.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    path = store_path(args.repo, args.root)
    try:
        if args.cmd == "fingerprints":
            raw = json.loads(args.file.read_text())
            items = gathered(raw if isinstance(raw, list) else [raw])
            keep = {n.strip().lstrip("#") for n in args.only.split(",") if n.strip()}
            missing = keep - set(items)
            if missing:
                raise StoreError(f"not in {args.file}: {', '.join(sorted(missing, key=int))}")
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "fingerprints.json").write_text(json.dumps({n: items[n][1] for n in keep}))
            (args.out / "updated.json").write_text(json.dumps({n: items[n][0] for n in keep}))
            return 0
        if args.cmd == "stale":
            sys.stdout.write(json.dumps(needs_scoring(load(path), json.loads(args.file.read_text()))) + "\n")
            return 0
        with update(path) as data:
            if args.cmd == "import":
                fps = json.loads(args.fingerprints.read_text()) if args.fingerprints else None
                import_scores(data, json.loads(args.file.read_text()), fps)
            elif args.cmd == "prune":
                prune(data, set(args.numbers))
            elif args.cmd == "pick":
                record_pick(data, args.number)
    except StoreError as e:
        sys.stderr.write(f"store.py: {e}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
