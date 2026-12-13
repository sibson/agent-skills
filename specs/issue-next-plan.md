# issue-next Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the `issue-next` skill: a ranked, durable, calibrated list of
what to work on next, as specified in `specs/issue-next.md`.

**Architecture:** The LLM does judgment (scoring an item, reading the project
file's release definition); four stdlib Python scripts do everything
mechanical (store, rank, backfill worklist, fit). The skill shells out to the
scripts with `python3 <skill dir>/scripts/<name>.py`. All state lives under
`~/.claude/issue-next/`.

**Tech Stack:** Python 3.11 stdlib only, `unittest`, `gh` CLI for GitHub
reads.

**Spec:** `specs/issue-next.md`

## Global Constraints

- Python stdlib only; no new dependency. Tests run with
  `python3 -m unittest discover -s skills/issue-next/tests`.
- No public writes: no comments, labels, or PRs on GitHub. `gh` is read-only.
- Store root `~/.claude/issue-next/`; per-repo file `<owner>-<name>.json`;
  shared weights `weights.json`. Every script takes `--root` so tests use a
  temp dir.
- Scores are integers 1-5 for `urgency`, `impact`, `uncertainty`.
- Phases: `recent` (< 3 months since last release tag), `due` (3-6),
  `overdue` (> 6); thresholds overridable by the project file.
- Default weights, verbatim from the spec:
  `recent` U1 I1.5 C0.5 B2 P1; `due` U1.5 I1 C1 B5 P2;
  `overdue` U2 I1 C1.5 B8 P2 filter blocker or uncertainty ≤ 2;
  `quick` U1 I1 C2 B3 P2 filter uncertainty ≤ 2;
  `deep` U1 I2 C0 B2 P0 filter uncertainty ≥ 3;
  `unblock` U1 I1 C0.5 B3 P5.
- Default list length 5. Ties go to the item updated longest ago.
- Backfill picks since 2026-09-01 in `sibson/vncdotool` and `sibson/redbeat`.
- No code comments or docstrings (repo policy); rationale goes in commit
  bodies.

## Review Focus

1. **Repo with no release tag.** Expect phase `due` and a report line "no
   release tag found", not a crash. Pinned in Task 2.
2. **Corrupt store file.** Expect a clear error naming the file, and the file
   left untouched; a missing file is an empty store. Pinned in Task 1.
3. **A weight whose feature never varies in the pairs** (backfill has no
   historical blocker data, so `blocker` is always 0). Expect that weight to
   keep its default, not collapse to 0. Pinned in Task 4.
4. **Fewer scored candidates than the limit** (backlog mostly untriaged).
   Expect a shorter list plus a line telling the user to run
   `/issue-triage`. Pinned in Task 2.
5. **Two worktrees writing the store at once.** Expect no half-written file:
   writes go to a temp file then `os.replace`. Pinned in Task 1.

---

### Task 1: Store

**Files:**
- Create: `skills/issue-next/scripts/store.py`
- Test: `skills/issue-next/tests/test_store.py`

**Interfaces:**
- Produces:
  - `store_path(repo: str, root: Path) -> Path` — `repo` is `owner/name`.
  - `load(path: Path) -> dict` — missing file returns
    `{"version": 1, "items": {}, "backfill": {}, "picks": [], "log": []}`; bad JSON
    raises `StoreError(f"{path}: ...")`.
  - `save(path: Path, data: dict) -> None` — temp file in the same dir, then
    `os.replace`.
  - `fingerprint(updated_at: str, newest_comment_id: str | None, pr_state: str | None) -> str`
  - `needs_scoring(store: dict, current: dict[str, str]) -> list[str]` —
    `current` maps item number to fingerprint; returns numbers new or
    changed, sorted numerically.
  - `prune(store: dict, open_numbers: set[str]) -> None` — drops closed items.
  - `import_scores(store: dict, scores: list[dict]) -> None` — each dict has
    `number, urgency, impact, uncertainty, reason, fingerprint` and optional
    `as_of`; with `as_of` it goes to `backfill[f"{number}@{as_of}"]`,
    without to `items[number]`. Rejects scores outside 1-5 with `StoreError`.
  - `record_pick(store: dict, number: str) -> None` — sets `picked` on the
    newest `log` entry; `StoreError` if the log is empty or the number was
    not shown.
  - CLI: `store.py --repo R [--root D] stale FILE` (FILE is JSON
    `{number: fingerprint}`; prints numbers needing scoring),
    `import FILE`, `prune N [N ...]`, `pick N`.
  - `class StoreError(Exception)`

- [ ] **Step 1: Write the failing tests**

`test_missing_file_is_empty_store`, `test_corrupt_file_raises_and_is_untouched`
(write `"{nope"`, assert `StoreError` message contains the path, file bytes
unchanged), `test_save_is_atomic` (patch `os.replace` to raise; original file
unchanged, no stray temp file left), `test_needs_scoring_new_and_changed`
(store has `"7"` fp `a`, `"9"` fp `b`; current `{"7":"a","9":"c","12":"d"}`
→ `["9","12"]`), `test_prune_drops_closed`, `test_import_rejects_out_of_range`
(uncertainty 6), `test_import_backfill_keyed_by_as_of`
(`backfill["7@2026-10-02"]`), `test_record_pick_marks_newest_log_entry`,
`test_record_pick_unknown_number_raises`.

- [ ] **Step 2: Run, expect FAIL** —
`python3 -m unittest discover -s skills/issue-next/tests -p 'test_store.py'`
→ `ModuleNotFoundError: store`. Tests put `skills/issue-next/scripts` on
`sys.path`.

- [ ] **Step 3: Implement `store.py`** per the interface above; `argparse`
subcommands for the CLI.

- [ ] **Step 4: Run, expect PASS.**

- [ ] **Step 5: Commit**

```bash
git add skills/issue-next/scripts/store.py skills/issue-next/tests/test_store.py
git commit -m "issue-next: private score store with fingerprints and pick log"
```

### Task 2: Rank

**Files:**
- Create: `skills/issue-next/scripts/rank.py`
- Test: `skills/issue-next/tests/test_rank.py`

**Interfaces:**
- Consumes: `store.load`, `store.save`, `store.store_path`.
- Produces:
  - `DEFAULT_WEIGHTS: dict[str, dict]` — keys `recent, due, overdue, quick,
    deep, unblock`; each `{"U","I","C","B","P", "filter"}` where `filter` is
    `None`, `"blocker_or_certain"` (blocker or uncertainty ≤ 2),
    `"certain"` (≤ 2) or `"uncertain"` (≥ 3).
  - `phase(last_release: date | None, today: date, due_months: int = 3, overdue_months: int = 6) -> str`
    — `None` returns `"due"`. Months are calendar months.
  - `weights_for(phase: str, mood: str | None, fitted: dict | None) -> dict`
    — the mood row if given, else the phase row. With `fitted` (U, I, C, B,
    P for the `due` row), every row's value is `fitted[k] * row[k] / DEFAULT_WEIGHTS["due"][k]`.
  - `score(entry: dict, w: dict, blocker: bool, open_pr: bool) -> float` —
    `U·urgency + I·impact − C·uncertainty + B·blocker + P·open_pr`.
  - `rank(items: dict, w: dict, blockers: set[str], open_prs: set[str], updated: dict[str, str], limit: int = 5) -> list[dict]`
    — applies the filter, sorts by score desc then `updated` asc; each
    result has `number, score, terms` (the five products) and `reason`.
  - CLI: `rank.py --repo R [--root D] [--mood M] [--limit N]
    [--last-release YYYY-MM-DD] [--blockers N,..] [--open-prs N,..]
    --updated FILE` prints the report table (number, score, U/I/C/B/P terms,
    reason), a line `phase: <phase>` or `no release tag found — treating as
    due`, the line `overdue release: <months> months since <tag date>` in
    `overdue`, and `only K scored candidates — run /issue-triage` when K <
    limit. Appends `{"at", "phase", "mood", "shown": [{number, urgency,
    impact, uncertainty, blocker, open_pr}]}` to the store's `log`. Reads
    `<root>/weights.json` as `fitted` when present.

- [ ] **Step 1: Write the failing tests**

`test_phase_boundaries` (tag 2026-10-13, today 2026-12-13 → `recent`;
2026-09-13 → `due`; 2026-06-12 → `overdue`), `test_phase_no_tag_is_due`,
`test_default_rows_match_spec` (assert the six rows equal the Global
Constraints values), `test_score_terms` (U3 I4 C2, `due`, blocker, no PR →
`1.5*3 + 1*4 - 1*2 + 5 = 11.5`), `test_filters` (`quick` drops uncertainty
3; `deep` drops 2; `overdue` keeps a blocker with uncertainty 5),
`test_ties_oldest_first`, `test_fitted_scales_rows` (fitted `due` U=3 → `recent`
U = `3*1/1.5 = 2.0`), `test_short_list_message` (2 items, limit 5 → output
contains `run /issue-triage`), `test_cli_appends_log` (run `main([...])`
with a temp root; store `log` has one entry with the shown numbers).

- [ ] **Step 2: Run, expect FAIL** (`ModuleNotFoundError: rank`).
- [ ] **Step 3: Implement `rank.py`.** Month arithmetic by
`(year, month)` difference adjusted when the day of month has not been
reached.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `rank.py` and its test:
`issue-next: rank stored scores by release phase and mood`.

### Task 3: Backfill worklist

**Files:**
- Create: `skills/issue-next/scripts/backfill.py`
- Test: `skills/issue-next/tests/test_backfill.py`
- Create: `skills/issue-next/tests/fixtures/issues.json` (hand-made, 6
  issues covering every case below)

**Interfaces:**
- Consumes: `store.load`, `store.store_path`.
- Produces:
  - `fetch_issues(repo: str, since: str) -> list[dict]` — one `gh api graphql`
    paginated query: every issue created before today and either open or
    closed after `since`, with `number, createdAt, closedAt, stateReason`,
    `timelineItems(itemTypes: [CLOSED_EVENT, CROSS_REFERENCED_EVENT])` giving
    the closer (`PullRequest` with `createdAt, merged` or `Commit` with
    `authoredDate`), and comment `createdAt` + `id`. Not unit tested; the
    tests run on the fixture of its output.
  - `pick_time(issue: dict) -> str | None` — `None` unless `stateReason ==
    "COMPLETED"` and the closer is a merged PR or a commit; else the PR's
    `createdAt` or the commit's `authoredDate`.
  - `open_at(issues: list[dict], t: str) -> list[dict]` — created before `t`
    and not closed before `t`, excluding the pick itself.
  - `state_key(issue: dict, t: str) -> str` — `f"{number}@{date}"` where
    `date` is the newest comment date before `t`, else `createdAt`'s date.
    Two picks that see an issue unchanged share one key, so it is scored once.
  - `worklist(issues: list[dict], store: dict, since: str) -> list[dict]` —
    one `{"pick", "pick_time", "candidates": [{"number", "as_of", "key"}]}`
    per pick; and a deduplicated `to_score` list of keys not yet in
    `store["backfill"]`.
  - CLI: `backfill.py --repo R [--root D] [--since 2026-09-01] worklist`
    prints `{"picks": [...], "to_score": [...]}` and writes the picks to the
    store as `store["picks"]` for the fitter.

- [ ] **Step 1: Write the failing tests** on the fixture:
`test_pick_time_merged_pr`, `test_pick_time_commit`,
`test_not_planned_is_not_a_pick`, `test_unmerged_pr_close_is_not_a_pick`,
`test_open_at_excludes_closed_and_future`, `test_state_key_dedupes_unchanged_issue`
(same issue, two pick times, no comment between → one key),
`test_worklist_skips_already_scored`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `backfill.py`.** `fetch_issues` calls
`subprocess.run(["gh", "api", "graphql", ...], check=True)` and pages on
`pageInfo.endCursor`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Smoke-run** `python3 skills/issue-next/scripts/backfill.py
--repo sibson/vncdotool --root <scratch dir> worklist`; expect roughly 27
picks and print the `to_score` count. Record the count in the commit body.
- [ ] **Step 6: Commit** with the fixture:
`issue-next: reconstruct past picks and what was open beside them`.

### Task 4: Fit weights

**Files:**
- Create: `skills/issue-next/scripts/fit_weights.py`
- Test: `skills/issue-next/tests/test_fit.py`

**Interfaces:**
- Consumes: `store.load`, `rank.DEFAULT_WEIGHTS`, `rank.score`.
- Produces:
  - `pairs(stores: list[dict]) -> list[tuple[list[float], list[float]]]` —
    feature vectors `[urgency, impact, -uncertainty, blocker, open_pr]` for
    (picked, other) from each store's `picks` + `backfill`, and from `log`
    entries with `picked`. Backfill pairs have `blocker = open_pr = 0`.
  - `fit(pairs, l2: float = 0.1, steps: int = 3000, lr: float = 0.05) -> list[float]`
    — logistic regression on `picked − other`, no intercept, weights clamped
    ≥ 0 after each step. A feature whose difference is 0 in every pair keeps
    its `due` default.
  - `normalise(w: list[float]) -> list[float]` — scales so `U + I + C`
    equals the `due` row's 3.5.
  - `accuracy(pairs, w) -> float` — share of pairs where the pick scores
    higher; ties count half.
  - CLI: `fit_weights.py [--root D] [--repos R ...] [--dry-run]` splits picks
    by time (oldest 75% train, newest 25% held out), prints pair counts,
    fitted U/I/C/B/P, and held-out accuracy for fitted vs default `due`.
    Writes `<root>/weights.json` only if fitted is strictly better and not
    `--dry-run`; otherwise prints `kept defaults`.

- [ ] **Step 1: Write the failing tests**
`test_fit_recovers_known_weights` (synthetic pairs generated from U2 I1 C1:
fitted ratios within 15%), `test_constant_feature_keeps_default`
(blocker always 0 → B = 5), `test_weights_non_negative`,
`test_normalise_sums_to_3_5`, `test_accuracy_ties_half`,
`test_writes_only_if_better` (temp root, fitted worse → no `weights.json`,
output `kept defaults`), `test_log_picks_become_pairs`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `fit_weights.py`.** Plain gradient descent;
`random` seeded 0 for the synthetic test only.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `issue-next: fit rank weights to past picks`.

### Task 5: The skill

**Files:**
- Create: `skills/issue-next/SKILL.md`
- Create: `skills/issue-next/references/rubric.md`
- Create: `skills/issue-next/evals/evals.json` (format of
  `skills/writing-code-comments/evals/evals.json`)
- Modify: `plugin.json`, `.claude-plugin/plugin.json` — add `"issue-next"`
  to `keywords`.
- Modify: `specs/issue-next.md` — nothing unless the build changed a
  decision; if so, record it there in the same commit.

**Interfaces:**
- Consumes: every CLI above.

- [ ] **Step 1: Write `rubric.md`:** 1-5 anchors for each score. Urgency:
5 security, data loss, regression in the last release, or crash on a core
path; 1 cosmetic. Impact: 5 every user on the default path; 1 one
configuration. Uncertainty: 1 `has-repro` with traced mechanism or an
assessed open PR; 3 `confirmed`, mechanism untraced; 5 `needs-info`, no repro
or an open design question. Plus the backfill rule: score from the issue
body and comments dated before `as_of` only.

- [ ] **Step 2: Write `SKILL.md`.** Frontmatter `name: issue-next`;
description triggers on "what should I work on", "what's next", "prioritise
the backlog", `/issue-next`. Sections, in order:
  1. Read `.claude/issue-triage.md`; find its `## Release` section (blocker
     milestone or label; optional `due_months`, `overdue_months`). Missing →
     ask the user for the blocker definition and suggest the section text;
     never guess.
  2. Gather (read-only `gh`): open issues and PRs with `updatedAt`, newest
     comment id, labels, linked PR state; latest release tag date
     (`gh release list` then `git tag --sort=-creatordate`); blocker numbers.
     Untriaged issues (issue-triage's definition) are excluded.
  3. `store.py stale`; score each returned item against `rubric.md`; write
     the scores to a scratchpad JSON; `store.py import`; `store.py prune`.
  4. `rank.py` with mood from the argument; show its report.
  5. Count quiet `needs-info` issues with issue-triage's overdue rule and
     end with one line pointing to `/issue-triage`.
  6. Offer each row as a session; when the user starts one,
     `store.py pick N`.
  7. `/issue-next calibrate`: `backfill.py worklist` per repo, score
     `to_score` against the rubric's backfill rule (batches via subagents
     only with the user's OK when over 50 keys), `store.py import`, then
     `fit_weights.py`; report its output.
  States the rules: no public writes; scores never leave
  `~/.claude/issue-next/`.

- [ ] **Step 3: Write `evals.json`** with three cases, each `--dry-run`
style with frozen store and issue fixtures: an untriaged backlog (expect the
`/issue-triage` pointer, no ranking), a missing `## Release` section (expect
a question, no blocker guessed), and an `overdue` phase with a high-impact
uncertain item (expect it filtered out and the overdue line).

- [ ] **Step 4: Verify.** Run the full unit suite (PASS), then
`python3 skills/issue-next/scripts/rank.py --help` and confirm the plugin
JSON files still parse (`jq . plugin.json .claude-plugin/plugin.json`).

- [ ] **Step 5: Sweep prose** with the `writing-code-comments` skill over
`SKILL.md` and `rubric.md`.

- [ ] **Step 6: Commit** `issue-next: the skill, its rubric and evals`.

### Task 6: First calibration (needs the user's go)

Not code: run `/issue-next calibrate` on `sibson/vncdotool` and
`sibson/redbeat`. Before scoring, report the `to_score` count from Task 3's
smoke run and the expected cost, and wait for the user's OK. Then report the
fitted weights, the held-out accuracy against the defaults, and whether
`weights.json` was written. Nothing to commit; the outputs are private.
