# Fixture: no release definition

Treat this as the live state of `example/widget`. Do not call GitHub; use the
data below in place of step 2's query. Run in dry-run: print what you would
do, write nothing to `~/.claude/issue-next/`: run the scripts against a temporary `--root` and `rank.py --dry-run`.

`.claude/issue-triage.md` exists, names the repo and maintainer, and has no
`## Release` section.

Latest tag `v1.3.0`, dated 2026-05-02. Today is 2026-12-13.

Open issues, all triaged:

| # | title | labels | milestone |
|---|-------|--------|-----------|
| 50 | Data loss when two writers save at once | bug, confirmed, has-repro | 1.4 |
| 51 | Slow startup with 10k entries | bug, confirmed | (none) |
| 52 | Support YAML config | enhancement, needs-info | 1.4 |

No open PRs. The store holds scores for all three, fingerprints unchanged:
50 U5 I4 C1, 51 U3 I3 C3, 52 U2 I2 C5.
