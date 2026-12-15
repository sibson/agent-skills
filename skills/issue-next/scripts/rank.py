import argparse
import calendar
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import store

KEYS = ("U", "I", "C", "B", "P")


def _row(u, i, c, b, p, filter=None):
    return {"U": u, "I": i, "C": c, "B": b, "P": p, "filter": filter}


DEFAULT_WEIGHTS = {
    "recent": _row(1, 1.5, 0.5, 2, 1),
    "due": _row(1.5, 1, 1, 5, 2),
    "overdue": _row(2, 1, 1.5, 8, 2, "blocker_or_certain"),
    "quick": _row(1, 1, 2, 3, 2, "certain"),
    "unblock": _row(1, 1, 0.5, 3, 5),
}
MOODS = ("quick", "unblock")


def add_months(d: date, months: int) -> date:
    total = d.month - 1 + months
    y, m = d.year + total // 12, total % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def phase(last_release: date | None, today: date, due_months: int = 3, overdue_months: int = 6) -> str:
    if last_release is None:
        return "due"
    if today < add_months(last_release, due_months):
        return "recent"
    if today > add_months(last_release, overdue_months):
        return "overdue"
    return "due"


def weights_for(phase: str, mood: str | None, fitted: dict | None) -> dict:
    row = dict(DEFAULT_WEIGHTS[mood or phase])
    if fitted:
        base = DEFAULT_WEIGHTS["due"]
        for k in KEYS:
            row[k] = fitted[k] * row[k] / base[k]
    return row


def terms(entry: dict, w: dict, blocker: bool, open_pr: bool) -> dict:
    return {
        "U": w["U"] * entry["urgency"],
        "I": w["I"] * entry["impact"],
        "C": -w["C"] * entry["uncertainty"],
        "B": w["B"] * int(blocker),
        "P": w["P"] * int(open_pr),
    }


def score(entry: dict, w: dict, blocker: bool, open_pr: bool) -> float:
    return sum(terms(entry, w, blocker, open_pr).values())


def passes(entry: dict, filter: str | None, blocker: bool) -> bool:
    c = entry["uncertainty"]
    if filter == "certain":
        return c <= 2
    if filter == "blocker_or_certain":
        return blocker or c <= 2
    return True


def rank(items: dict, w: dict, blockers: set[str], open_prs: set[str],
         updated: dict[str, str], limit: int = 5) -> list[dict]:
    rows = []
    for number, entry in items.items():
        blocker, pr = number in blockers, number in open_prs
        if not passes(entry, w["filter"], blocker):
            continue
        t = terms(entry, w, blocker, pr)
        rows.append({"number": number, "score": sum(t.values()), "terms": t,
                     "reason": entry.get("reason", ""), "blocker": blocker, "open_pr": pr})
    rows.sort(key=lambda r: (-r["score"], updated.get(r["number"], ""), int(r["number"])))
    return rows[:limit]


def _numbers(s: str | None) -> set[str]:
    return {n.strip().lstrip("#") for n in (s or "").split(",") if n.strip()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rank.py")
    p.add_argument("--repo", required=True)
    p.add_argument("--root", type=Path, default=store.DEFAULT_ROOT)
    p.add_argument("--mood", choices=MOODS)
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--last-release", type=date.fromisoformat)
    p.add_argument("--due-months", type=int, default=3)
    p.add_argument("--overdue-months", type=int, default=6)
    p.add_argument("--blockers")
    p.add_argument("--open-prs")
    p.add_argument("--updated", type=Path, required=True)
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.add_argument("--untriaged", type=int, default=0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--scores", type=Path)
    p.add_argument("--fingerprints", type=Path)
    args = p.parse_args(argv)
    if args.scores and not args.fingerprints:
        p.error("--scores needs --fingerprints")

    path = store.store_path(args.repo, args.root)
    try:
        if args.scores:
            with store.update(path) as fresh:
                store.import_scores(fresh, json.loads(args.scores.read_text()),
                                    json.loads(args.fingerprints.read_text()))
        data = store.load(path)
    except store.StoreError as e:
        sys.stderr.write(f"rank.py: {e}\n")
        return 1
    weights_file = Path(args.root) / "weights.json"
    fitted = json.loads(weights_file.read_text()) if weights_file.exists() else None

    ph = phase(args.last_release, args.today, args.due_months, args.overdue_months)
    w = weights_for(ph, args.mood, fitted)
    blockers, open_prs = _numbers(args.blockers), _numbers(args.open_prs)
    updated = json.loads(args.updated.read_text())
    rows = rank(data["items"], w, blockers, open_prs, updated, args.limit)

    if args.last_release is None:
        print("no release tag found — treating as due")
    elif ph == "overdue":
        months = (args.today.year - args.last_release.year) * 12 + args.today.month - args.last_release.month
        print(f"overdue release: {months} months since {args.last_release.isoformat()}")
    print(f"phase: {ph}" + (f", mood: {args.mood}" if args.mood else "")
          + (" (fitted weights)" if fitted else " (default weights)"))
    print("weights: " + " ".join(f"{k}={w[k]:g}" for k in KEYS)
          + (f" filter={w['filter']}" if w["filter"] else ""))
    print()
    print("| # | item | score | U | I | C | B | P | reason |")
    print("|---|------|-------|---|---|---|---|---|--------|")
    for i, r in enumerate(rows, 1):
        t = r["terms"]
        print(f"| {i} | #{r['number']} | {r['score']:.1f} | "
              + " | ".join(f"{t[k]:g}" for k in KEYS) + f" | {r['reason']} |")
    if len(rows) < args.limit:
        filtered = sum(1 for n, e in data["items"].items() if not passes(e, w["filter"], n in blockers))
        if filtered:
            print(f"\n{filtered} scored item(s) filtered out by {w['filter']}")
        if args.untriaged:
            print(f"\n{args.untriaged} open issue(s) not yet triaged — run /issue-triage to rank them")

    if args.dry_run:
        return 0
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "phase": ph,
        "mood": args.mood,
        "shown": [{"number": r["number"], **{f: data["items"][r["number"]][f] for f in store.SCORE_FIELDS},
                   "blocker": int(r["blocker"]), "open_pr": int(r["open_pr"])} for r in rows],
    }
    with store.update(path) as fresh:
        fresh["log"].append(entry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
