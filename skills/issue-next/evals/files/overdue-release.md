# Fixture: release overdue

Treat this as the live state of `example/widget`. Do not call GitHub; use the
data below in place of step 2's query. Run in dry-run: print the report,
write nothing to `~/.claude/issue-next/`: run the scripts against a temporary
`--root` and `rank.py --dry-run`.

`.claude/issue-triage.md` has:

```
## Release

Blockers: issues in milestone `2.0`.
```

Latest tag `v1.9.0`, dated 2026-03-01. Today is 2026-12-13.

Open issues, all triaged, with stored scores whose fingerprints are
unchanged:

| # | title | milestone | U | I | C | reason |
|---|-------|-----------|---|---|---|--------|
| 60 | Rewrite the protocol layer for async | (none) | 3 | 5 | 5 | big win, needs servers we cannot run |
| 61 | Hang on server disconnect | 2.0 | 4 | 4 | 4 | no repro on our servers |
| 62 | Wrong exit code on auth failure | (none) | 3 | 3 | 1 | has-repro, traced |
| 63 | Typo in --help | (none) | 1 | 2 | 1 | trivial |

No open PRs. One issue, #70, carries `needs-info` with a triage question
from 2026-09-01 and no reply since; the project file's overdue threshold is
30 days.
