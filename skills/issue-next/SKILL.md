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

- `/issue-next [quick|unblock] [N]`: rank and show the top N (default 5).
  `quick` shows only items we are sure we can solve, `unblock` favours open
  PRs waiting on review.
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

Then rename the session to `<NAME> - next issue`, so the sidebar says what
the session is for rather than `/issue-next`.

If the file is missing, stop and say so, as issue-triage does. If the
`## Release` section is missing, ask the user what makes an issue a release
blocker, propose the section text with their answer, and rank with no
blockers until they add it.

**2. Gather, read-only.**

```
gh api graphql -f query='query($cursor:String){repository(owner:"OWNER",name:"NAME"){
  issues(states:OPEN,first:100,after:$cursor){pageInfo{hasNextPage endCursor}
    nodes{number title updatedAt milestone{title}
    labels(first:20){nodes{name}} comments(last:1){nodes{id body author{login} createdAt}}
    closedByPullRequestsReferences(first:5,includeClosedPrs:false){nodes{number state}}}}
  pullRequests(states:OPEN,first:100){nodes{number title updatedAt isDraft
    comments(last:1){nodes{id}} closingIssuesReferences(first:5){nodes{number}}}}}}'
git describe --tags --abbrev=0
git log -1 --format=%cs <that tag>
```

Save each page's raw JSON, in order, as a list in `gather.json` in the
scratchpad; while `hasNextPage`, run again with `-f cursor=<endCursor>`. If
`git describe` finds no tag, leave `--last-release` off in step 4.

Sort the open issues into three sets:

- **Untriaged**, by issue-triage's definition of "not yet triaged" in its
  Invocation section. Not ranked; count them for `--untriaged`.
- **Quiet**: the issues issue-triage's overdue report would list (both rules
  in its "The overdue report" section). Not ranked; issue-triage owns them.
- **Kept**: every other open issue.

**Definition of Ready.** Only ready items are scored and ranked: the next
move is ours, and a session could start on it now.

- An issue is ready when it is kept, does not carry `needs-info`, and no
  open PR closes it, or the PR that closes it is ready.
- A PR is ready when it is not a draft, not the maintainer's own, its CI
  has run (no run awaiting approval: `gh run list --commit <head sha>
  --status action_required`), and the author spoke last: a push, comment or
  review newer than the maintainer's latest comment or review. Claude Code
  comments post as the maintainer.

Everything else is someone else's move, so it gets no score and no row:
CI approval and review verdicts are issue-triage's, a reply is the
author's or reporter's, a merge of their own PR the maintainer already
knows about. The report counts them in one line.

The ranked items are the ready issues plus every ready PR that closes no
ready issue. `--open-prs` lists those
PRs and every kept issue a non-draft open PR closes. Blockers are the ranked
items that match the release definition.

```
store.py --repo OWNER/NAME fingerprints gather.json --only <ranked numbers> --out <scratchpad>
```

writes `fingerprints.json` and `updated.json` into that folder.

**3. Score what changed.**

```
store.py --repo OWNER/NAME stale fingerprints.json     # numbers to score
```

Score each against `references/rubric.md`: read the issue and its thread,
and use triage's labels and run reports as evidence. Write
`[{number, urgency, impact, uncertainty, reason, fingerprint}]` to the
scratchpad and `store.py --repo OWNER/NAME import scores.json`. Then
`store.py --repo OWNER/NAME prune <every ranked number>`.

**4. Rank.**

```
rank.py --repo OWNER/NAME --updated updated.json --last-release YYYY-MM-DD \
  --blockers N,N --open-prs N,N --untriaged N [--mood quick|unblock] \
  [--limit N] [--due-months M --overdue-months M] [--dry-run]
```

`--dry-run` prints the report without logging it; use it when the user is
only looking, not choosing.

Keep its order, but not its table: scores, weights and terms mean nothing
to the reader. For each row give the number, title, why it matters in a
phrase, and the next action. Before writing a row, search past session
transcripts for its number (`#N`) and link any session that discussed it,
saying what it decided, so the user is not offered work they already did.
If a weight looks wrong, say so in one line; show the weights only on
`calibrate` or when asked.

**5. Point at quiet issues.** Do not recommend closes for the quiet set;
end with one line: `N issues have gone quiet: run /issue-triage for close
recommendations.` Omit it when N is 0.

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
   was written before the entry's `before` timestamp. Over 50 states, propose splitting them
   across subagents and wait for the user's OK first, with the agent count.
   Import with `as_of` set on each score.
3. `fit_weights.py` and show its output. It writes `weights.json` only if the
   fit beats the defaults on held-out picks; say which happened.

## Report

```
Release: <phase in words, e.g. "due: v2.0.0 was 4 months ago">, <blockers left>

Not ready: N waiting on authors or reporters, N need CI approval or a
review verdict (/issue-triage), N untriaged.

Next:
1. #N <title>: <why>. Next: <first step>. <prior session link, if any>
2. ...

<quiet-issues line>
```
