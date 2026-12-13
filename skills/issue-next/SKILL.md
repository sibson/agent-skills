---
name: issue-next
description: Rank this repository's triaged issues and open PRs into a short list of what to work on next, pushing toward the next release, and start sessions from it. Use whenever the user asks what to work on next, what's next, what to pick up, to prioritise or rank the backlog, how close the next release is, or invokes /issue-next. Also use for `/issue-next calibrate`, which fits the ranking weights to the user's past picks.
---

# What to work on next

`issue-triage` turns a backlog into labelled, evidenced issues. This skill
reads that backlog and answers "what now?" with a short ranked list, each row
ready to become a session. It pushes toward a release every 3-6 months.

The judgment is yours: scoring an item against `references/rubric.md`. The
arithmetic is not: storing scores, ranking, rebuilding past picks and fitting
weights are scripts in `scripts/`, beside this file. Run them with
`python3 <this skill's directory>/scripts/<name>.py`. Never re-rank by hand
or adjust a score to move an item up the list; if the order looks wrong, say
which weight looks wrong.

## Rules

- **Read-only on GitHub.** Post no comment, apply no label, open no PR.
  Scores are the maintainer's private view of the backlog and never leave
  `~/.claude/issue-next/`.
- **Score once.** A score is reused until the item's fingerprint changes.
  Re-scoring an unchanged item costs money and moves the ranking for no
  reason.
- **Never guess a release blocker.** If the project file does not say what a
  blocker is, ask.

## Invocation

- `/issue-next [quick|deep|unblock] [N]`: rank and show the top N (default 5).
  `quick` favours items we are sure we can solve, `deep` hard ones worth the
  time, `unblock` open PRs waiting on review.
- `/issue-next calibrate`: rebuild past picks and fit the weights. See below.

## Procedure

**1. Read the project file.** `.claude/issue-triage.md` at the repo root
gives `OWNER/NAME` and the maintainer login. It also holds the release
definition, in a section like:

```
## Release

Blockers: issues in milestone `2.1`, or labelled `release-blocker`.
due_months: 3
overdue_months: 6
```

If the file is missing, stop and say so, as issue-triage does. If the
`## Release` section is missing, ask the user what makes an issue a release
blocker, propose the section text with their answer, and rank with no
blockers until they add it.

**2. Gather, read-only.**

```
gh api graphql -f query='{repository(owner:"OWNER",name:"NAME"){
  issues(states:OPEN,first:100){nodes{number title updatedAt milestone{title}
    labels(first:20){nodes{name}} comments(last:1){nodes{id body author{login}}}
    closedByPullRequestsReferences(first:5,includeClosedPrs:false){nodes{number state}}}}
  pullRequests(states:OPEN,first:50){nodes{number title updatedAt isDraft
    comments(last:1){nodes{id}} closingIssuesReferences(first:5){nodes{number}}}}}}'
git tag --sort=-creatordate | head -1    # and its date: git log -1 --format=%cs <tag>
```

Page past 100. Keep only triaged issues, by issue-triage's definition of
"not yet triaged" in its Invocation section; untriaged ones are not ranked.
An open PR that closes a kept issue marks that issue `open_pr`; a non-draft
PR with no linked issue is an item of its own. Blockers are the kept items
that match the release definition.

Write, to the scratchpad: `fingerprints.json` mapping each item number to
`store.fingerprint(updatedAt, newest comment id, linked PR state)` (call it
via `python3 -c`), and `updated.json` mapping number to `updatedAt`.

**3. Score what changed.**

```
store.py --repo OWNER/NAME stale fingerprints.json     # numbers to score
```

Score each against `references/rubric.md`: read the issue and its thread,
and use triage's labels and run reports as evidence. Write
`[{number, urgency, impact, uncertainty, reason, fingerprint}]` to the
scratchpad and `store.py --repo OWNER/NAME import scores.json`. Then
`store.py --repo OWNER/NAME prune <every kept number>`.

**4. Rank.**

```
rank.py --repo OWNER/NAME --updated updated.json --last-release YYYY-MM-DD \
  --blockers N,N --open-prs N,N [--mood quick|deep|unblock] [--limit N] \
  [--due-months M --overdue-months M]
```

Show its output as it is: the phase line, the weights, and the table with
each weight's term, so a wrong weight is visible. Add each row's title and,
for the first three, one line on the first step a session would take.

**5. Point at quiet needs-info.** Count the issues issue-triage's overdue
report would list (its "The overdue report" section). Do not rank them or
recommend closes; end with one line: `N needs-info issues have gone quiet:
run /issue-triage for close recommendations.` Omit it when N is 0.

**6. Start sessions.** Offer each row as a session, with a brief built from
the issue, its score reason and the first step. When the user starts one,
`store.py --repo OWNER/NAME pick N`; that record is what calibration learns
from, and items shown but not picked count against their scores.

## Calibrate

`/issue-next calibrate [OWNER/NAME ...]` fits the weights to what the user
actually picked. Weights are the user's taste, shared across repos, in
`~/.claude/issue-next/weights.json`.

1. Per repo, `backfill.py --repo OWNER/NAME worklist` rebuilds past picks
   since 2026-09-01 and lists the issue states still to score. Report the
   count of picks and of states before scoring anything.
2. Score each `to_score` entry under the rubric's Backfill rule: only what
   was written on or before `as_of`. Over 50 states, propose splitting them
   across subagents and wait for the user's OK first, with the agent count.
   Import with `as_of` set on each score.
3. `fit_weights.py` and show its output. It writes `weights.json` only if the
   fit beats the defaults on held-out picks; say which happened.

## Report

```
phase: due (default weights)        ← or the overdue / no-tag line above it
weights: U=1.5 I=1 C=1 B=5 P=2

| # | item | score | U | I | C | B | P | reason |
...

<first steps for rows 1-3>
<needs-info line>
```
