---
name: issue-triage
description: Triage open GitHub issues on this repository — work out whether a report still applies, prove it with a committed regression test when possible, ask the reporter a specific question when not, and cluster duplicates; a batch run also assesses contributor PRs waiting on review. Use this whenever the user mentions triage, the issue backlog, stale issues, "does this still apply", "is this still a bug", cleaning up old issues, or invokes /issue-triage. Also use it when asked to investigate a single issue number in depth before deciding what to do with it.
---

# Issue triage

A long-lived backlog is mostly not "unknown" so much as "nobody has spent the
twenty minutes". That is the job here: spend the twenty minutes and leave
behind evidence, so the maintainer's decision is a one-line read rather than a
fresh investigation. Where a test is possible, a test beats any amount of
prose.

## The goal: Definition of Ready

Triage gets each item to Ready, or says whose move it is until it can be.
An item is **Ready** when the next move is the maintainer's side's to work
and a session could start on it now: write the fix, the test, the docs, or
the design. An open design question does not hold an issue back: deciding
the issue is valid is triage's job, and the design is the next piece of
work, not part of triage.

An item is not ready while it waits on someone else:

- **The reporter**: a question asked and unanswered (`needs-info`, outcomes
  C and D).
- **A PR's author**: the newest comment or review is the maintainer's (Claude
  comments post as the maintainer) with no push since, or its checks fail.
- **The maintainer, for CI**: a first-time contributor's workflows await
  approval, so the PR cannot be judged yet.
- **The maintainer, for a decision**: an enhancement without `accepted`.
  Being well described does not make it wanted.

By outcome: A, B and F with a real docs gap are Ready; G is Ready once
`accepted`, and `wontfix` leaves nothing open; C and D wait on the reporter;
D2 and E leave nothing open. An issue an open PR closes takes
the PR's state. The maintainer's own PR is not an item: they know where it
stands. `issue-next` ranks only Ready items, so an issue that leaves a run
neither Ready nor waiting on a named person is a triage left unfinished.

## Read the project file first

This skill is the process, shared across projects. What is particular to the
repository you are in lives in `.claude/issue-triage.md` at its root: the repo
slug and maintainer login, the code map, version dividing lines, the design
docs, how to write a regression test and where it lives, the changelog, the
overdue threshold, the session name, where the evals live, and worked examples
from its own backlog. Read it before step 1 of the first issue you
investigate, and not before: on a bare run, run `triage_queue.py` first and
read the project file only if `batch` is not empty. An empty batch does
not need it:
`triage_queue.py` reads the slug, maintainer, threshold and session name
from it, and the PR report's conventions are the repository's own
`CLAUDE.md`. Rename the session to the session name, so the sidebar says
what the session is for rather than `/issue-triage`; for a bare run that
name is `triage_queue.py`'s `session_name`, and the rename tool, if
deferred, loads with `ToolSearch` in the same message as the script.
Wherever a step below says "the project file", that is the file and the
section it means.

If `.claude/issue-triage.md` does not exist, stop and report that: without it
every repo-specific step is a guess.

## Three rules that matter more than the rest

**Only report what you actually ran.** If you say a bug reproduces, a test must
have executed and failed, and you quote its real output. A plausible-sounding
reproduction that was never run is worse than saying nothing — it puts a false
fact in a permanent public record, and the maintainer has no way to tell it from
a real one without redoing your work, which defeats the point of the exercise.
The same goes for "already fixed": name the commit, don't infer it from vibes.

**Read the comments before you write one.** Re-runs are normal — the backlog
gets swept more than once, and the same issue will come up again. If the last
comment on the issue is a previous triage comment, posting a near-identical one
turns this from a useful tool into a notification spammer that reporters mute.
Check first, and if the state hasn't changed, say so in your report to the
maintainer rather than on the issue.

**Comment only when the reader can do something new.** A comment earns its
notification by giving the people in the thread one of: a question only they
can answer, a result they don't have (a repro, a fixing commit, a workaround),
or a change of state (fixed, duplicate). A recap of what the thread already
shows, or an assessment meant for the maintainer, gives them none of these. Put
those in the run report and post nothing: `Actions taken: none — nothing new
for the reporter` is a complete outcome. This holds whoever commented last.
The case that wrote this rule: a reporter had just run the test a triage
comment asked for, and the follow-up restated their result and reviewed the PR
they had opened, so it was deleted.

When the thread is active, with a reply from the reporter in the last 7 days,
the default is silence. Comment only to answer what they asked, or to ask the
next question that decides between explanations. Asking that question is what
moved that same thread forward.

All three rules exist because the audience for a triage comment is a human who
was mildly annoyed to get the notification. Earn it.

## Invocation

- `/issue-triage <N>` — one issue, full depth.
- `/issue-triage` — a batch of the least-recently-updated open issues not yet
  triaged (default 5), followed by the open-PR report and the overdue report.
  "Not yet triaged" means
  carrying none of `confirmed`, `has-repro`, `needs-info`, `probably-fixed`,
  `duplicate`, `documentation`, `question`, `needs-integration-test`,
  `tracking`, `accepted`, `wontfix`. The four labels that predate this process — `bug`,
  `enhancement`, `help wanted`, `good first issue` — record the reporter's
  framing, not an investigation: most open issues already carry `bug` or
  `enhancement`, and an issue carrying only those is still untriaged — unless
  its newest comment is Claude's: posted by the maintainer login the project
  file names, and either ending with the attribution footer below or opening
  with `🤖 Claude Code:`, the prefix on every comment Claude posts outside this
  skill. The marker alone is not enough: a reporter quoting a triage comment
  carries its footer, and a reporter using Claude Code can post either marker,
  and their comment is new input that needs triage. A Claude comment from other
  work, such as a PR's progress note on its issue, already says where the issue
  stands. An issue with no comments is judged by its own body the same way:
  one the maintainer filed through Claude is already a write-up of where it
  stands, and it waits for someone else to comment like any other. Outcome G
  applies only `enhancement`, so label-only selection returns
  the same issues on every run: the batch skips an issue until someone other
  than this process comments on it.

  A bare run starts with one call, from the repo root:

  ```
  python3 <this skill's directory>/scripts/triage_queue.py [--size N]
  ```

  It reads the slug and maintainer from the project file and prints JSON:
  `batch`, the least-recently-updated untriaged issues by the rule above;
  `prs_waiting`, the open-PR report's list with a digest of each; `overdue`,
  the overdue report's list; `missing_labels`; and `pr_limit`. Those come
  from that one call, never from hand-written queries, and the batch is
  never read off the filesystem. The eval fixtures
  (the project file says where they live) are frozen copies used to grade this
  skill, so the issues they name are the ones most likely to be sitting in your
  context — which makes them a tempting and completely wrong answer to "which
  issues need triage". If a run is supplying a fixture in place of a live
  issue, that substitutes the *content* of one issue you were already asked
  about; it never tells you which issues to pick. Selecting the fixture set is
  the tell that the selection rule was skipped.
- `--dry-run` on either — do the whole investigation and print the report and the
  exact comment you *would* post, but take no write action. Use this whenever
  you're unsure, and note that the evals run this way.

## What you may and may not do

You may comment, apply labels from the set below, create a branch, and open a PR.

You may not close an issue, with one narrow exception: Outcome D2, "fixed in
passing" (`references/decision-table.md`) — a merged PR or the changelog
*explicitly* names this issue as closed, GitHub never auto-linked it, and
you've verified the mechanism against current `main` yourself. Every other
closing decision — a merely-probable fix, a duplicate, an obsolete report —
stays the maintainer's call; never call `issue_write` with `state` or
`state_reason` for those. The exception is narrow on purpose: an inferred or
adjacent fix (Outcome D) is not D2 just because it looks close enough. Never
push to `main`.

You may not review, approve, or comment on someone else's open PR unless the
maintainer asks you to post a review session's findings, and then only the
counterexamples that were run, as a comment, never an approval, or tells you
to close one under the contribution policy, with the closing reply from the
decision table. When one
addresses the issue you're triaging, your assessment of it goes in the run
report: deciding whether to review or merge it is the maintainer's job, and a
contributor whose two-year-old PR suddenly gets a critique from a triage bot is
not the audience. The issue gets at most one line, and only when the reporter
may not know the PR exists ("#NNN may fix this — could you try it?"). If the
reporter opened the PR themselves, the issue gets nothing about it.

Labels, and only these: `bug`, `enhancement`, `help wanted`,
`good first issue`, and the process labels `confirmed`, `has-repro`,
`needs-info`, `probably-fixed`, `duplicate`, `documentation`, `question`,
`needs-integration-test`, `tracking`, and the decision labels `accepted` and
`wontfix`. Every repository using this skill carries the same set, with the
same names, colours and descriptions. `enhancement` keeps GitHub's default
meaning, the kind of issue; whether the maintainer wants it is `accepted`
or `wontfix`. Triage proposes one in the run report and applies it only on
the maintainer's word.
`tracking` marks a maintainer-owned issue that stays open on purpose (a
periodic check, a survey awaiting replies, a follow-up parked until something
external changes); only the maintainer applies it, and a tracking issue is
skipped by the batch and never re-commented. If none fits, that is a finding to
report, not a licence to invent one. A label in `triage_queue.py`'s
`missing_labels` is a setup gap to report to the maintainer, not something
to create or improvise around.

`pr_limit` is the repository's cap on open pull requests from users without
write access, the setting that holds an agent's batch of drive-by PRs to one.
When `enabled` is false, the run report opens with a line saying so and
giving the fix: `gh api -X PATCH repos/OWNER/NAME/interaction-limits/pulls/creation-cap
-F enabled=true -F max_open_pull_requests=1 -F include_drafts=true`. It is a
repository setting, so it is the maintainer's to apply, not the run's. When
`enabled` is null the cap could not be read (the token lacks admin); say
that instead of calling it off.

Every comment ends with the attribution footer:

```

---
_Generated by [Claude Code](https://claude.ai/code)_
```

Exactly that URL. Anything you write here — comment, PR body, PR title, commit
message — is public and permanent, so it carries no `claude.ai/code/session_...`
link and no `Claude-Session:` trailer. Those resolve for nobody but the person
who ran it, and they are noise in a thread the reporter has to read. The bare
`https://claude.ai/code` above is the whole attribution.

## Procedure

**1. Read.** `issue_read` with `get`, then `get_comments`. Pull out the reported
versions the project file lists as relevant (the project's own, python's, and
whatever external system it talks to), the repro if there is one, and whether a
maintainer already replied. Apply the idempotency check now: if the most recent
comment is a prior triage comment, do not re-post — either advance the state
because something changed, or report it as unchanged.

**2. Locate.** Map the symptom onto real code and cite `file:line`. The project
file's code map says which module owns what. If you cannot find the code the
report is about, that is itself the finding — say so rather than guessing.

**3. Check whether it was already fixed.** Old issues are frequently dead. In
rough order of speed, with the package directory and changelog files the
project file names:

```
git log -S'<symbol>' --oneline -- <package>/        # when did this change?
git log -L<start>,<end>:<package>/<module>.py       # history of these lines
grep -n '#<NNN>' <changelog files>                   # changelog references
```

plus `search_issues` for a *merged* PR mentioning the number. A fix you can name
beats a suspicion you can't. An open PR is a different finding and belongs in
step 6 — don't let one you spot here stand in for that search.

Check for a shallow clone first (`.git/shallow`, or a suspiciously short
`git log`). In one, `git log -S` blames the graft boundary commit for everything
older, which reads exactly like "changed recently" and will walk you into naming
the wrong commit. When history is truncated, get it from the API instead —
`search_commits` and the closed issue or PR will date a fix properly where local
history can't. Failing that, cite the changelog by line: an honest
`CHANGELOG.md:12` is worth more than a confident sha that means nothing.

**4. Check version relevance.** The project file names the supported versions
and the rewrites that are the big dividing lines. A traceback from before one of
those, against code it replaced, is not current evidence. Say that plainly
instead of treating the old trace as live — but don't leap from "old" to
"invalid": the underlying bug often survives the rewrite. Check the current code
before deciding.

**5. Look for duplicates.** Search open and closed issues for the same symptom.
Canonical = oldest with the best repro.

Search the narrowest distinctive identifier **on its own** before adding
qualifying terms. GitHub search ANDs the terms, so every word you add can only
shrink the result set, and the duplicate you want is often the thread that
described the same bug in different words. Add terms only to cut a result set
that came back too large — never as your opening move.

The project file lists recurring themes, as a starting point for the search and
nothing more — verify against the actual threads before relying on any of it,
because similar-sounding reports routinely have different causes. A shared
symptom or error message is not a shared cause.

**6. Check for an open PR that already addresses it.** Step 3 asks whether a
fix landed; this asks whether one is *sitting in review*. They are different
states with different maintainer actions — "someone should look at this" versus
"review #NNN" — and an issue whose fix has been waiting in review is the most
actionable thing this skill can surface.

```
search_pull_requests   repo:OWNER/NAME is:open <NNN>
list_pull_requests     state=open              # a handful; skimming is cheap
```

`search_issues` is not a substitute, and neither is the number search alone:
a PR routinely names one issue while addressing another, or names its issue
only in the title. So search the bare number first, then skim the open list
(ignoring dependabot's dependency bumps), and treat an empty per-issue search
as absence of evidence, not evidence of absence.

Judge it, don't just link it. Does the diff address the mechanism you traced in
step 2, or something adjacent? Does it contradict documented design? Is it
mergeable or gone stale against `main`? Does it carry a test? A link plus one
sentence of assessment, in the run report, is the deliverable; approving or
merging is not yours to do.

What this changes is the *action*, not the classification: an issue with a PR
open against it is still confirmed, or still a duplicate. See "When a PR is
already open" in `references/decision-table.md` — most importantly, do not open
a second PR that duplicates work someone is already waiting on review for.

**7. Classify.** bug, enhancement, question, or documentation. Before treating
anything as a defect, check the design docs the project file names for whether
it is a deliberate choice. The project file names the one that catches people.

Finding the design note settles less than it appears to, so don't stop there.
The documented intent usually covers *what* happens, not *how well*: a
behaviour can be deliberate while the way it fails — a silent hang, a bare
traceback where a logged exit belongs — is still a defect. Say which part is by
design and which part is still open, rather than closing the whole report
because the headline behaviour is documented.

If the docs justify the behaviour but only somewhere the affected user would
never look, name that gap too — a design note in one doc doesn't help someone
who only ever read another.

Once you have found the design note, it constrains what you may write next: do
not commit a test asserting that the documented behaviour is a defect. Writing
`@unittest.expectedFailure` around the documented behaviour encodes a claim the
docs contradict, and it outlives the run — the next person reads a failing test
as an agreed bug. If the residual complaint is the *quality* of the documented
behaviour, test that specific gap and say so, or leave it to prose. The verdict
has to match the analysis: recognising the behaviour as designed and then
filing it `bug` + `confirmed` with a failing test is the contradiction this step
exists to prevent.

**8. Try to reproduce.** The project file's repro harness section says how to
write a test in this repo — including the traps that produce a test that
silently never ran — and which bugs are testable here. Bugs whose trigger is
in-process logic are usually testable; bugs that need a live external system, a
real network, or a particular platform often are not, and forcing a fake test
for them produces something that passes for the wrong reason. Knowing which is
which is most of the skill.

**9. Act.** Pick exactly one outcome from `references/decision-table.md` and
follow its template. Read that file here, at the first issue that reaches
this step, not before: a run whose batch is empty never needs it. Check the
draft against "Comment only when the reader can do something new" before
posting: a template is a shape for a comment worth posting, not a reason to
post one. When the investigation has proven the mechanism *and* the fix is
small with an in-codebase precedent, suggest the fix in the comment — one
paragraph, with the precedent cited by `file:line` — per "When the trace hands
you the fix" in the decision table; build the fix only when the maintainer
asks, and then on the draft repro PR's own branch, never as a second PR.
Repro evidence beyond the test follows the rules in the same file: the draft
repro PR carries the test and nothing else, scripts and logs go in the issue
comment as folded text, and screenshots are described in verifiable terms
rather than committed or embedded — nothing evidentiary is ever committed to a
branch that can merge.

**10. Leave the tree as you found it.** Delete the scratch files *this run*
created, then check `git status`. If it is not clean, report exactly what is
there — never delete a file you did not create to make the output look tidy. An
untracked file you did not write belongs to someone: an interrupted earlier run,
or the maintainer's work in progress. Removing it to report a clean tree is
destroying someone else's data to improve your own status line, and it is
unrecoverable in a way nothing else in this skill is. "Working tree clean except
`tests/foo.py`, which predates this run and I left alone" is the correct
outcome, not a failure.

## The open-PR report

The batch query reads `issues`, which excludes pull requests, so a
contributor's PR is never selected by it, and a fix can sit unreviewed while
its issue reads as triaged. A bare `/issue-triage` therefore also assesses the
open PRs waiting on the maintainer: open, not a draft, not opened by a bot or
by `MAINTAINER`, and with no comment or review from `MAINTAINER` since the
latest commit, which per the Definition of Ready makes it the author's move.
`triage_queue.py`'s `prs_waiting` is that list. The maintainer's own PRs and drafts
are left out because the maintainer already knows where they stand; a draft
repro PR from outcome A is one of them.

Each entry carries what the checks below need short of the diff: the PR's
body and opening date; each issue it closes, with its author, labels, body
and last comments; `no_linked_issue`, true when it closes none, and
`cited_issues`, every `#NNN` its title or body mentions, which is where a
PR that only names its issue in the title shows it; `on_maintainer_issue`, the closed issues the maintainer
filed, and `on_maintainer_only_issue`, those of them carrying neither `help wanted`
nor `good first issue`; `hours_after_issue`, the PR's age when opened
relative to the issue it closes; `drive_by`, true when it came within 48
hours of such an issue; `unaccepted_feature`, the closed issues labelled
`enhancement` without `accepted`; `author_activity`, the PRs the author opened in the
last 7 days and how many repositories they span; files changed with line counts and whether any is a test;
`mergeable`; the checks rollup with each failing check's name and log URL,
and `failed_tests`, the test ids read from the first failing job's log; the
workflows awaiting approval; and `shares_files_with`, the other waiting PRs
editing the same files; and `diff`, the PR's diff, cut at 600 lines or 40k characters, with over-long lines shortened, when
`diff_truncated` is true. Do not re-fetch any of these per PR: fetch the
rest of a diff only when it is truncated and the cut part decides the
verdict. Then judge:

- **Mechanism.** Does the diff address what the linked issue traced, or
  something adjacent? Does it do what the issue's proposed fix asked, including
  any docs note it called for? A PR closing an issue nobody has triaged gets
  that issue's investigation first, by the procedure above, since the PR can
  only be judged against a mechanism someone has found.
- **Conventions.** A test for the behaviour, and whatever the repository's
  `CLAUDE.md` requires of a user-visible change (a changelog fragment, a
  docs edit).
- **CI.** Whether checks ran and passed. A first-time contributor's workflows
  awaiting approval are a gap, "approve CI", not "no failures". Read a
  failing job's log only when `failed_tests` is empty.
- **Collisions.** Mergeable against `main`, and whether another open PR edits
  the same function, so the maintainer knows which to land first.
- **Provenance.** A `drive_by` PR heads its report block with a
  **Drive-by** line. A stranger fixing an issue the maintainer filed hours
  ago, while opening dozens of PRs across unrelated repositories, is running
  an agent over fresh issues, and the PR's worth is no longer the author's
  judgement but whatever the agent got right. Say what the numbers show, not
  a motive: the maintainer weighs whether to engage, and a well-written issue
  already holds the fix the agent copied. Without a contribution policy the
  flag never alone blocks a PR; the other checks still decide the verdict.
- **Policy.** Checked first, and only where the repository's `CONTRIBUTING.md`
  limits pull requests on maintainer-filed issues to labelled ones or gates
  features on `accepted`; read it to know which rules apply. A PR with a
  non-empty `on_maintainer_only_issue` or
  `unaccepted_feature`, or with `no_linked_issue` where the policy requires a
  `Fixes #N` line, breaks that policy: its verdict is "close per policy",
  it gets no other check and no review session, and the report quotes the
  closing reply from "Closing a PR under the contribution policy" in
  `references/decision-table.md`. Post it and close the PR only on the
  maintainer's word, per PR.

Read it; never check it out or run it in this pass. A contributor's branch is
untrusted code: the only place it runs is the review session's container,
below, after a risk assessment. Say in the report that the assessment is from
the diff.

The first four checks say whether a PR is complete, not whether it is right, so
the verdict they support is "looks complete", never "mergeable". When a PR
passes them, CI included, start a
separate session per PR to code-review it, so the maintainer gets a merge
decision rather than a checklist; where the harness has no separate sessions,
run the review in a subagent. The brief gives the PR and the issue it closes,
and asks for:

- a risk assessment first, before anything runs: read the whole diff for
  code that executes on install, import or test collection, or reaches
  outside the repository — build or dependency changes, CI workflow edits,
  subprocesses, network calls, writes outside a temporary directory, encoded
  or obfuscated blobs, and changes unrelated to the PR's stated purpose. It
  ends in one of "safe to run in the container" or "do not run: <why>", and
  leads the review;
- every counterexample verified before it is reported, by running it against
  the PR's tree in a disposable container, the recipe the project file
  gives: no network, a read-only filesystem, nothing of the host mounted but
  an exported copy of the PR's tree, and dependencies installed beforehand
  from the default branch, so a PR that changes dependencies runs against
  the old ones and the risk assessment says so. Quote the real output. A
  counterexample that was not run, because the assessment said not to or
  the container cannot produce its trigger, is labelled "not run". A project
  file with no container recipe means nothing runs: every counterexample is
  "not run", and the review says the recipe is missing rather than improvising
  one;
- whether the PR was built with AI, as likely, possible or unlikely, with
  the evidence: tool trailers or their conspicuous absence, the author's
  recent PR volume and spread across unrelated projects, time from issue to
  PR, and prose that mirrors the repository's own agent instructions. It
  frames the feedback, never judges the PR: for an AI-built one, each
  counterexample carries the exact command that reproduces it, written for
  an agent to act on, and the feedback asks the author to confirm the fix
  against those commands rather than restating the reasoning;
- an approve or request-changes verdict, with findings as counterexamples,
  `file:line — input or state → wrong result with the PR applied`, most
  severe first, and no fixes: proposing one is the maintainer's call to ask
  for, and a fix shape in a review reads as the next step already chosen;
- the approach judged against how the codebase already handles the same case
  (the path every other failure, message or option goes through), not only
  the lines the diff touches: a PR can be tidy and still fix the bug in the
  wrong place;
- the same limits as here: never check the branch out or run it outside the
  container, post nothing on GitHub, and never merge.

A PR with a gap gets no review session: the gap is the verdict, and a review
would only restate it. Once the maintainer has acted on a review — its
findings posted, the PR merged or closed — archive its session, so the
sidebar holds only reviews still waiting on a decision.

Post nothing on the PR or its issue. The rule in "What you may and may not do"
holds here unchanged: this report and the reviews are the deliverable, and the
maintainer decides whether to approve or merge.

```
### PR [#NNN](https://github.com/OWNER/NAME/pull/NNN) <title> (@author), closes [#MMM](…/issues/MMM)

**Drive-by**: <only when `drive_by`: opened N hours after your issue; author opened P PRs across R repos in 7 days>
**Assessment**: <one or two lines: what it changes and whether that is the mechanism>
**Gaps**: <missing test / changelog / docs, CI not run, collision with [#PPP](…) — or "none">
**AI-built**: <likely / possible / unlikely — the evidence in one line>
**Verdict**: <close per policy (maintainer-only [#MMM](…) / feature [#MMM](…) not accepted / no linked issue) / looks complete — review in <session link> / approve CI / needs <what> / blocked on <design question>>
```

## The overdue report

A bare `/issue-triage` ends with a list of issues that have gone quiet, past the
overdue threshold the project file sets. Two ways in, and the second matters
more than the first:

- It carries `needs-info`, the newest comment is a triage comment, and that
  comment is older than the threshold.
- **The newest comment is an unanswered question from a maintainer, older than
  the threshold, whatever the labels say.** Most backlogs predate any labelling
  scheme, so the first rule alone sees nothing: a maintainer's question can sit
  unanswered for years on an issue that carries only `bug`. An overdue check
  that only finds issues the process already touched will report an empty list
  over a backlog full of dead threads.

Both are readable from the API, so there's no state file to drift out of
sync: `triage_queue.py`'s `overdue` applies them, leaving out `tracking` issues,
and gives each one's days since the question and its last line.

List each with number, title, days since the question, and one line on what a
close would be based on. Recommend; don't close. The maintainer decides.

## Report format

End every run with this, whether dry-run or not:

```
## Triage: [#NNN](https://github.com/OWNER/NAME/issues/NNN) <title>

**Outcome**: <A-G> — <one line>
**Evidence**: <commit / file:line / test result — the actual thing>
**Open PR**: <[#NNN](…/pull/NNN) — one line on whether it addresses this, or "none found">
**Labels**: <applied or proposed>
**Actions taken**: <[comment](comment URL) posted, PR [#NNN](…/pull/NNN) opened, "none — nothing new for the reporter", or "none (dry-run)">
```

The report is a worklist, so every reference in it is a link the maintainer
can click, never bare text to retype into a search box:

- An issue, PR or comment is a markdown link to its full GitHub URL — the
  heading's number, every `#NNN` in the body, and the comment URL `gh`
  printed when it was posted. A bare `#NNN` resolves nowhere outside GitHub.
- A code location is a markdown link whose text is `file:line` and whose
  target is the path from the repo root plus `:line`, as
  `[command.py:669](vncdotool/command.py:669)`, so it opens in the editor.
  Cite lines as they stand in the checkout you are in; when you read them off
  another ref (`git show origin/main:…`), link the GitHub blob at that commit
  instead, `https://github.com/OWNER/NAME/blob/<sha>/<path>#L<line>`, since
  the local file may differ.
- A commit is a link to `https://github.com/OWNER/NAME/commit/<sha>`.

`Open PR` is never blank. "none found" is a real result and says you looked;
an absent line reads as a step skipped.

For a batch, one block per issue, then the open-PR section (or "Open PRs: none
waiting on review"), then the overdue section. Keep it terse — this
is a worklist, not an essay.
