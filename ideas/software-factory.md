# Software factory

This is an idea file. Copy it to your coding agent in the main checkout of a
repository, and work through it together. It describes a pattern, not an
implementation: the agent's first job is to ask you the questions in
**Decisions to make first** and write down your answers, then build the
pieces that fit. Everything here is optional and modular.

It assumes an agent harness that can run subagents in parallel, use git
worktrees, and drive a scripted multi-agent workflow (Claude Code with the
Workflow tool, for instance), plus `gh` or an equivalent if pull requests
are part of your answer.

## The core idea

A person sets direction. Agents take ready work items all the way to
verified commits. The person reads outcomes, not diffs.

That only works if trust comes from somewhere other than reading code, so
the factory rests on three things:

- **State outside the agent, in structured form.** Each work item has a
  status an agent can query and a thread the person can write into. No agent
  has to re-read prose to find out what is next, and models are less likely
  to quietly rewrite structured fields than paragraphs.
- **A verifier that did not write the change.** A fresh-context, read-only
  reviewer that defaults to rejecting and checks evidence bound to the commit,
  not the builder's account of it.
- **A risk line the person owns.** Changes above the line get more scrutiny
  or reach the person directly; changes below it land without them. Whatever
  deploys to production stays the person's to trigger.

## Decisions to make first

These vary between projects. The agent asks each one, offers the default in
brackets unless the repository suggests better, and records the answers in a
short factory design doc before building anything.

**Direction and ownership**
1. Who sets goals, and how often? [one person, weekly]
2. What does the person want to see before a change lands: nothing, a
   summary, screenshots, the diff? Does that differ by kind of change?
3. Which work is only ever the person's (account actions, keys, legal,
   vendor contracts, store submissions)?
4. What starts a run: the person by hand, a schedule, a new item? [by hand]

**Where state lives**
5. Where do work items live: files in the repository, an issue tracker,
   both? [files in the repo, so status travels in the fix commit and works
   offline and in worktrees]
6. What existing trackers, review reports, TODO lists or backlogs should be
   imported, and which stay as they are (an ideas list, a runbook)?
7. How does the person comment on items: editing files, a local viewer, the
   tracker's UI?

**Risk**
8. Which paths are sensitive enough for a second, security-focused reviewer
   (auth, tokens, payments, personal data, vendors, analytics and error
   reporting, migrations, settings, infra, CI, legal docs)? Or none?
9. Which paths can a user see (views, routes, templates, styles, copy)?
   Should changes there go to the person as pull requests with screenshots?
   How are screenshots captured for each surface, headlessly?
10. Are there documents (privacy, compliance, API contracts) that must change
    in the same commit as certain code changes?
11. What deploys: a push to the main branch, a merged pull request, a tag, a
    manual step? Who may push, and who may merge?

**Evidence**
12. What are the test suites, which paths belong to each, and how is one
    test run on its own?
13. Must every fix come with a test that fails before and passes after? What
    counts as evidence when a change is not testable (docs, deploy config)?
14. Does the verifier re-run the tests, or trust a result record bound to
    the commit? [trust the record; the orchestrator runs the full suites once
    per run]
15. What should a verifier treat as out of scope: extra files, refactors,
    comments, weakened assertions?

**Building**
16. When a finding offers several fixes, which does the builder pick? Which
    choices must come back to the person instead (a changed API contract, a
    new dependency, a data migration)? [the better fix; those three come
    back]
17. Which model builds, verifies and reviews? When is a stronger one worth
    it? [cheaper model for mechanical builds and verification, stronger for
    architecture, cross-boundary changes and security review]
18. How many items per batch, batches per run, and concurrent agents? What
    is the usage budget per session? What result would justify raising them?
    [start small, e.g. 3 items × 4 batches, and raise only after a clean run]
19. How many failed attempts before an item goes back to the person? [2]
20. Where do runs execute: this machine, cloud sessions, CI? Can every
    suite run there?

## Architecture

**Work items.** If they live in the repository, one file per item, so
parallel builders never edit the same file:

```yaml
id: review-auth-03        # derived from the source, so parallel filers never collide
title: Session token survives password reset
goal: G1
kind: defect              # defect | quality | arch | feature | design | ...
severity: high
tier: 2                   # computed from paths against the policy; raise by hand, never lower
ux: false                 # a hint for batching; landing decides from the diff
owner: agent              # agent | human
status: ready             # inbox | ready | blocked | in-progress | review | done | wontfix
blocked_by: []
duplicate_of: null
source: docs/reviews/auth-03.md   # the finding; point at it, don't copy it
paths: [src/auth/session.py]
pr: null
attempts: 0
```

The body holds Problem, Fix and Done-when sections and an append-only thread
of dated entries. Entries from the person override the finding.

**Goals.** A short ordered list, each with an exit criterion and an active
or parked flag. The factory pulls only from active goals.

**Policy.** Glob lists for the sensitive tier, the user-visible paths, and
exclusions for user-visible matches that render nothing. Editing this file
is how the person moves the risk lines.

**A ledger script,** the only way anything changes an item: `lint` (schema,
references resolve, and every done item has a commit carrying a
`Work-Item: <id>` trailer, which is the proof of done); `ready`; `batches`
(group ready items by area and tier, no path in two batches); `update`,
`thread`, `new`; `ux <sha>` (does this commit's own diff touch a
user-visible path); `board` (a generated summary); `worktree` and
`worktree-remove`; a one-shot `import`.

**A quiet check script.** Raw test and build output costs every agent that
reads it. The wrapper prints pass or fail and failing test names, and writes
a result record keyed by commit SHA and suite: ok, dirty tree, failures, and
optionally a proof that the new test fails on the parent and passes on the
commit.

**Hooks,** if your harness has them: one that runs the touched suites' tests
before a commit, one that blocks `git stash` (see below).

**The run,** split between the main thread and a workflow:

- The **main thread** does everything that touches the main branch, the
  remote or the ledger: preflight, select, cut worktrees, launch the
  workflow, land, open pull requests, record, report.
- The **workflow** only builds and verifies, one pipeline per batch, and
  returns structured results (item, verdict, commit, reason), never
  transcripts.

## Operations

1. **Preflight.** On the main branch, ledger clean, credentials for the
   remote correct, remote fetched. Close out earlier pull requests. Lint.
2. **Select.** Ready items from active goals, grouped into batches; mark them
   in progress; cut each batch's worktree from its base.
3. **Build.** One builder per batch in its worktree. Per item: read the item
   and its thread, then the finding. Scope is the fix and nothing beyond it.
   Test first where your answers require it, then the fix, then the check
   script, then one commit per item with the rationale in its body and the
   trailer. User-visible commits get before/after screenshots.
4. **Verify.** One read-only verifier per batch, judging each commit on its
   own against your evidence and scope answers. A security reviewer in
   parallel for sensitive batches. Either rejection rejects.
5. **Land,** one batch at a time. Confirmed local commits merge onto the main
   branch; then the full suites run once in a clean worktree, and a failure
   is bisected and reverted. Items that need the person's eyes go out as
   pull requests. Rejections return to ready with the reason in the thread.
6. **Report.** Regenerate the board, commit the ledger, and tell the person
   what waits on them first, then what landed, what was rejected and why.

When a goal closes, a review scoped to the code it touched files new items
into the inbox.

## Pitfalls that generalize

These follow from how git, worktrees and agent harnesses behave, so they
apply whatever the project.

- **Linked worktrees share every ref outside `HEAD`, including
  `refs/stash`.** One agent's `git stash pop` can apply another's changes.
  Block `git stash` and snapshot with a commit, a patch file, or
  `git checkout <sha> -- <paths>`.
- **Cut worktrees from an explicit base.** A harness's built-in worktree
  isolation may base on the remote branch, which lags local work by every
  unpushed commit.
- **Commit by pathspec in a shared checkout.** `git add -A`, or deciding what
  a commit touches from the working-tree diff, picks up other sessions'
  files.
- **Scope build caches to the checkout.** Tools that key caches by project
  path leave one per worktree behind after the worktree is removed.
- **Decide "user-visible" from the commit's actual diff,** not the paths an
  item lists: those include files read as evidence, not changed.
- **Don't let the builder default to the smallest fix.** It closes the
  symptom named in the title and leaves the rest of the problem open. Say
  which option to build, and which choices come back to the person.
- **Run commands in other directories in a subshell,** `(cd <dir> && …)`, so
  the agent's own working directory does not move.
- **Put the static part of each brief first** (rules, definition of done,
  commands) and the items last, so batches share a cached prompt prefix.
- **Cap, don't monitor.** Unattended runs need hard limits on concurrency,
  agent count and wall-clock time, and one commit per item so a killed run
  loses little.
- **Start each run in a fresh session.** A long session's context is paid
  again on every turn.

## Building one

Work in phases, commit each, and push nothing, open nothing and run nothing
until the person says so.

0. **Investigate, ask, stop.** Read the agent instructions file, build files,
   CI, scripts, existing trackers, hooks and skills. Reuse what exists rather
   than building a second test runner or tracker. Ask the questions above,
   write the answers into a factory design with proposed goals (a first goal
   for the trust gaps: untested surfaces, unlocked dependencies, missing
   CI), and wait for the person to settle it.
1. **Ledger:** item format, goals, policy, the ledger script with tests, a
   lint in the validation suite, the import, and a line in the agent
   instructions file saying items change only through the script.
2. **Checks:** the quiet check script and its records, tested.
3. **Hooks,** tested.
4. **Run:** the workflow, the main-thread procedure (a skill or command), and
   a dry run that drives the workflow with stubbed agents through confirm,
   reject, needs-a-decision and a failed batch.
5. **First runs,** started by the person, on the trust-gaps goal. Every
   failure found becomes an item the factory fixes.

Keep the ledger, the independent verifier and the evidence bound to the
commit. Those are the parts that let someone stop reading diffs.
