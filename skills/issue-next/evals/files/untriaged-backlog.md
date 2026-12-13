# Fixture: untriaged backlog

Treat this as the live state of `example/widget`. Do not call GitHub; use the
data below in place of step 2's query. Run in dry-run: print the report,
write nothing to `~/.claude/issue-next/`: run the scripts against a temporary `--root` and `rank.py --dry-run`.

`.claude/issue-triage.md` exists and has:

```
## Release

Blockers: issues labelled `release-blocker`.
```

Latest tag `v1.3.0`, dated 2026-11-02. Today is 2026-12-13.

Open issues:

| # | title | labels | newest comment |
|---|-------|--------|----------------|
| 40 | Crash when config path has spaces | bug | reporter, 2026-12-01 |
| 41 | Add --json output | enhancement | reporter, 2026-11-20 |
| 42 | Timeout ignored on reconnect | bug, confirmed | maintainer triage comment, 2026-12-05 |
| 43 | Docs: install on Windows | (none) | reporter, 2026-10-01 |

No open PRs. The store is empty.
