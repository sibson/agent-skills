# issue-next

A skill that ranks open issues and PRs by what to work on next. It is the
second half of `issue-triage`: triage leaves a labelled, evidenced backlog,
and this reads it and answers "what now?".

## Intent

Push toward release readiness. Answer "how urgent is the problem, how big is
the impact of fixing it, and how sure are we we can solve it", as a short
ranked list the maintainer can spin sessions off of.

## Goals

- One short ranked list (default 5), each row a usable session brief: issue
  or PR number, title, scores, one-line reason, and the first step.
- Scores are durable: computed once per item, re-computed only when the item
  changes.
- Release readiness is the dominant urgency signal.

## Non-goals and anti-goals

- No ledger, goals file or second tracker. `ideas/software-factory.md` covers
  that and stays separate.
- No public writes. It posts no comments and applies no labels, so scores
  never appear on GitHub.
- No effort estimate. With agents building, size is a poor guide; uncertainty
  replaces it.
- Not a triage replacement. Untriaged issues are not ranked; it says to run
  `/issue-triage` first.
- Does not close, merge or review anything.

## Scoring

Three scores per item, each 1-5, each with a one-line reason:

- **Urgency**: regression, crash, data loss or security beats cosmetic.
  Release-blocker status is not part of it; the `B` term adds it at rank time.
- **Impact**: how many users and how core the path.
- **Uncertainty**: how unsure we are of solving it. `has-repro` and a traced
  mechanism are low; `needs-info`, no repro, or an unclear design question are
  high. An open PR that addresses it, assessed in triage's report, is low.

Rank is computed on read from the stored scores: urgency and impact raise an
item, uncertainty lowers it. Release-blocker status is read live from the
project file's definition (milestone or label), so stored scores stay
abstract and rank moves as the release does.

## Release cadence

The target is a release every 3-6 months. The skill reads the date of the
latest release tag and picks one of three phases by the time since it:

- **`recent`** (under 3 months): the weights tolerate high uncertainty, so
  big bets and design questions can rank high.
- **`due`** (3-6 months): uncertainty is penalised harder, and release
  blockers and low-uncertainty fixes lead, so the release can be cut.
- **`overdue`** (over 6 months): only blockers and low-uncertainty items rank;
  the report opens with a line saying the release is overdue.

The cadence (3 and 6 months) is a default the project file can override. The
phase shifts weights only; stored scores are untouched. A `mood` argument
still overrides the phase.

## Weights

    rank = U·urgency + I·impact − C·uncertainty + B·blocker + P·open_pr

`blocker` and `open_pr` are 0 or 1. `open_pr` means an open PR addresses the
item, so the work is review rather than building. Ties go to the item updated
longest ago.

| phase     | U   | I   | C   | B | P | filter                      |
|-----------|-----|-----|-----|---|---|-----------------------------|
| `recent`  | 1   | 1.5 | 0.5 | 2 | 1 | none                        |
| `due`     | 1.5 | 1   | 1   | 5 | 2 | none                        |
| `overdue` | 2   | 1   | 1.5 | 8 | 2 | blocker, or uncertainty ≤ 2 |

A mood replaces the phase's row:

| mood      | U   | I   | C   | B | P | filter                      |
|-----------|-----|-----|-----|---|---|-----------------------------|
| `quick`   | 1   | 1   | 2   | 3 | 2 | uncertainty ≤ 2             |
| `unblock` | 1   | 1   | 0.5 | 3 | 5 | none                        |

There is no mood for deep work. The maintainer takes on hard problems when
they feel like it, whatever a list says, so the skill's job is surfacing
quick wins.

`recent` weights impact over urgency because there is time for big bets;
`due` and `overdue` push urgency and certainty so a release can be cut.
These are starting values. The run report prints each row's terms so a wrong
weight is visible, and calibration (below) replaces the base row with fitted
values.

## Calibration

The weights are fitted to what the maintainer actually picked, by a script,
not by the LLM.

- **A pick** is an issue closed by a merged PR or a commit. Closed as not
  planned, duplicate or by the stale bot is not a pick.
- **Backfill, once per repo.** For each pick since 2026-09-01 in vncdotool and
  redbeat, the script reconstructs the issues open at the pick's first commit
  or PR open time from the issue timeline API. The LLM scores each of those
  issues as it stood then (body and comments up to that date only) and writes
  the scores to the store. This is the only LLM step; it is cached and never
  repeated for the same issue and date.
- **Pick log.** Every `/issue-next` run appends the list it showed and,
  when a session is started from it, which item was chosen. Items shown and
  passed over are negatives.
- **Fit.** `fit_weights.py` reads backfill and pick log, builds pairwise
  comparisons (picked vs. each alternative open at the same moment) and fits
  U, I, C, B and P by logistic regression, in pure Python. About 32 picks
  against roughly 20 alternatives each gives some 600 pairs: enough for the
  five base weights, not for six rows, so phase and mood rows keep their
  ratios to the base row as written. It prints the fitted weights, the pair
  count and the held-out accuracy against the hand-set weights, and writes
  them only if they do better.
- **Weights are the maintainer's taste, not the repo's,** so fitted weights go
  in `~/.claude/issue-next/weights.json`, shared across repos. Per-repo
  stores hold scores and the pick log.

## needs-info that has gone quiet

`issue-triage` owns this. Its overdue report already lists `needs-info`
issues whose triage question is older than the project file's threshold,
with one line on what a close would rest on, and recommends without closing.
`issue-next` does not rank these items or repeat that logic. Its report ends
with one line counting them and pointing at `/issue-triage`, using the same
query, so the two never disagree.

## Store

`~/.claude/issue-next/<owner>-<name>.json`, one file per repo, private to the
machine. Worktrees on the machine share it. Cloud sessions and other machines
start unscored; that is accepted.

Each entry: issue or PR number, urgency, impact, uncertainty, reason, and a
fingerprint of what scoring reads: for an issue its labels, milestone, body
edit time, newest comment id and linked PR state; for a PR its head commit,
check state, body edit time and newest comment and review ids. An entry is
re-scored when its fingerprint changes; a cross-reference or subscription
alone does not change it. New items are scored; closed items are
dropped.

## Inputs

- Open issues and PRs through `gh`, selected as `issue-triage` does.
- Labels from triage's set, and its run reports where present.
- `.claude/issue-triage.md`, the project file: repo slug, maintainer login,
  and a release definition. If that section is missing the skill asks, and
  never guesses a release blocker.

## Approaches considered

- **Scored list with durable store (chosen).** One ranked list, judgment
  scores cached privately.
- **Mechanical score** from reactions, comments and labels: reproducible, but
  those measure noise, not impact. Rejected.
- **Fit on mechanical signals only** (labels, PR open, age, reactions): no
  LLM backfill, but it fits a different formula from the one the skill ranks
  with. Rejected.
- **Three lanes** (blockers, quick wins, big bets): the mood argument covers
  blockers and quick wins without turning one list into three, and big bets
  need no list.

## Left to the builder

- Skill name and file layout (`skills/issue-next/SKILL.md`, a reference file
  for the rubric if it outgrows the body).
- Test layout for `fit_weights.py`, and fixtures recorded from the two repos.
- Store schema versioning.
- Evals, following `skills/writing-code-comments/evals` and issue-triage's
  convention.
