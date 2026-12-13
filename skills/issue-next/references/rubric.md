# Scoring rubric

Score each item 1-5 on three axes and write one line of reason that names
the deciding fact. Score the item as it stands, not what it would take to fix.

## Urgency: how much it hurts to leave it

| | |
|---|---|
| 5 | Security hole, data loss, or a regression shipped in the latest release; or a crash on a core path |
| 4 | Wrong result or hang on a core path, with no workaround |
| 3 | Wrong result with a workaround, or a crash on a rarely used path |
| 2 | Missing feature people ask for; rough error message |
| 1 | Cosmetic, docs wording, nice-to-have |

Leave release-blocker status out of this score: `rank.py` adds it from the
project file, so the score stays valid when the release definition changes.

## Impact: how many people a fix reaches

| | |
|---|---|
| 5 | Every user on the default path |
| 4 | Most users, or every user of a major feature |
| 3 | One common configuration, platform or server |
| 2 | An uncommon configuration |
| 1 | One reporter's setup |

Reactions and duplicate reports are evidence for impact. Comment count is not.

## Uncertainty: how unsure we are that we can solve it

| | |
|---|---|
| 1 | `has-repro` with a traced mechanism, or an open PR that triage assessed as addressing it |
| 2 | `confirmed` and the mechanism is traced to `file:line`, but no committed test |
| 3 | `confirmed`, mechanism untraced |
| 4 | Plausible report with no repro; or the fix needs a design choice the maintainer has not made |
| 5 | `needs-info`; needs hardware, a server or a platform we cannot run; or an open design question |

## Backfill

When scoring a past state (`as_of` is set), read only the issue body and the
comments posted before the entry's `before` timestamp, the moment of the pick.
Labels, linked PRs and later comments are hindsight and must not move the
score. Fetch the comments with timestamps and drop the later ones before
reading:

    gh issue view N --repo OWNER/NAME --json body,comments \
      --jq '{body, comments: [.comments[] | select(.createdAt < "BEFORE") | .body]}'

GitHub returns the body as last edited, so a body rewritten after the pick
leaks hindsight that this filter cannot remove. Score what the body says, and
say in the reason when it reads as written after the fact.
