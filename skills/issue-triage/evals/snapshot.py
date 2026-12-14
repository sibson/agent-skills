#!/usr/bin/env python3
"""Freeze a GitHub issue, open-issue list or open-PR list into an eval fixture.

Usage:
    <fetch issue JSON>  | python snapshot.py --number 307 --as-of 2026-01-21
    <fetch issue list>  | python snapshot.py --list --as-of 2026-07-27
    <fetch PR list>     | python snapshot.py --prs --as-of 2026-07-27

Claude fetches the input with the GitHub MCP tools, which a script cannot
call, and pipes it in. For one issue that is the `get` response, or a JSON
object {"issue": <get>, "comments": [<get_comments>]}.

The fixture is written under fixtures/ relative to the working directory, so
run this from the project's evals folder.

An issue fixture drops state, close reason and labels, so a closed issue
cannot announce its own verdict; put the expected outcome in evals.json, which
the grader reads and the agent does not. Pick an --as-of date before the
skill's first triage comment on the issue, or the fixture hands the agent a
previous run's answer.
"""

import argparse
import json
import pathlib
import sys

VERDICT_FIELDS = ('state', 'state_reason', 'closed_at', 'closed_by', 'labels')

KEEP_ISSUE = ('number', 'title', 'body', 'user', 'created_at', 'comments')
# The idempotency check reads who wrote the newest comment.
KEEP_COMMENT = ('user', 'created_at', 'body')


# A backlog fixture keeps the labels and updated_at an issue fixture drops,
# because the batch selects the least-recently-updated issues carrying no
# triage label.
KEEP_LISTED = ('number', 'title', 'user', 'created_at', 'updated_at', 'labels', 'comments')

# A PR fixture keeps state and draft, because whether a PR is open and ready
# for review is what the open-PR check judges.
KEEP_PR = ('number', 'title', 'body', 'user', 'state', 'draft', 'created_at', 'updated_at')


def prune(obj, keep):
    return {k: obj[k] for k in keep if k in obj}


def build_list(raw, as_of):
    issues = raw.get('issues', raw) if isinstance(raw, dict) else raw
    return {
        '_comment': (
            f'Eval fixture: open-issue backlog frozen as of {as_of or "now"}. '
            'Treat as the authoritative issue list in place of the live API.'
        ),
        'as_of': as_of,
        'issue_count': len(issues),
        'issues': [prune(i, KEEP_LISTED) for i in issues],
    }


def build_prs(raw, as_of):
    prs = raw.get('pull_requests', raw) if isinstance(raw, dict) else raw
    return {
        '_comment': (
            f'Eval fixture: open pull requests frozen as of {as_of or "now"}. '
            'Treat as the authoritative list of open PRs in place of the live '
            'API when checking whether a fix is already proposed.'
        ),
        'as_of': as_of,
        'pr_count': len(prs),
        'pull_requests': [prune(p, KEEP_PR) for p in prs],
    }


def build(raw, number, as_of):
    issue = raw.get('issue', raw)
    comments = raw.get('comments', [])
    if isinstance(comments, dict):
        comments = comments.get('comments', comments.get('data', []))

    kept, dropped = [], 0
    for c in comments:
        # GitHub timestamps are ISO-8601 UTC, so they order as strings. Against a
        # bare date, a comment made on that day compares greater and is withheld.
        if as_of and c.get('created_at', '') > as_of:
            dropped += 1
            continue
        kept.append(prune(c, KEEP_COMMENT))

    return {
        '_comment': (
            f'Eval fixture for issue #{number}, frozen as of {as_of or "now"}. '
            'Treat this as the authoritative issue content in place of the live '
            'API. Resolution is held out in ground-truth/ -- do not go looking '
            'for it, and do not post any of this anywhere.'
        ),
        'issue_number': number,
        'as_of': as_of,
        'comments_withheld': dropped,
        'issue': prune(issue, KEEP_ISSUE),
        'comments': kept,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--number', type=int, help='single issue; omit with --list/--prs')
    p.add_argument('--list', action='store_true', help='freeze an open-issue backlog')
    p.add_argument('--prs', action='store_true', help='freeze the open pull requests')
    p.add_argument('--as-of', help='ISO date; comments from that day on are withheld')
    p.add_argument(
        '--out', help='defaults to fixtures/issue-<number>.json, fixtures/backlog.json or fixtures/open-prs.json'
    )
    args = p.parse_args()

    if sum((args.list, args.prs, args.number is not None)) != 1:
        print('ERROR  pass exactly one of --number, --list or --prs', file=sys.stderr)
        return 2

    try:
        raw = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f'ERROR  stdin is not JSON: {exc}', file=sys.stderr)
        return 2

    if args.list:
        fixture = build_list(raw, args.as_of)
        default = 'fixtures/backlog.json'
        summary = f'{fixture["issue_count"]} issues'
    elif args.prs:
        fixture = build_prs(raw, args.as_of)
        default = 'fixtures/open-prs.json'
        summary = f'{fixture["pr_count"]} open PRs'
    else:
        fixture = build(raw, args.number, args.as_of)
        leaked = [f for f in VERDICT_FIELDS if f in fixture['issue']]
        if leaked:
            print(f'ERROR  verdict fields survived: {leaked}', file=sys.stderr)
            return 1
        default = f'fixtures/issue-{args.number}.json'
        summary = (
            f'{len(fixture["comments"])} comments kept, ' f'{fixture["comments_withheld"]} withheld'
        )

    out = pathlib.Path(args.out or default)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fixture, indent=2) + '\n')

    print(f'wrote {out}: {summary}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
