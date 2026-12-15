import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import backlog

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def issue(number, labels=(), comment=None, body="report", author="reporter", closed_by=()):
    return {"number": number, "title": f"issue {number}", "updatedAt": "2026-12-01T00:00:00Z",
            "lastEditedAt": None, "body": body, "author": {"login": author}, "milestone": None,
            "labels": {"nodes": [{"name": n} for n in labels]},
            "comments": {"nodes": [comment] if comment else []},
            "closedByPullRequestsReferences": {"nodes": [{"number": n, "state": "OPEN"} for n in closed_by]}}


def comment(body, author="sibson", at="2026-12-01T00:00:00Z"):
    return {"id": f"c-{body[:5]}", "body": body, "author": {"login": author}, "createdAt": at}


def pr(number, author="contrib", closes=(), rollup="SUCCESS", pushed="2026-12-02T00:00:00Z",
       review_at=None, draft=False):
    return {"number": number, "title": f"pr {number}", "updatedAt": "2026-12-02T00:00:00Z", "lastEditedAt": None,
            "isDraft": draft, "headRefOid": "sha", "authorAssociation": "CONTRIBUTOR", "author": {"login": author},
            "commits": {"nodes": [{"commit": {"committedDate": pushed, "statusCheckRollup": {"state": rollup}}}]},
            "comments": {"nodes": [comment("look again", at=review_at)] if review_at else []},
            "reviews": {"nodes": []},
            "closingIssuesReferences": {"nodes": [{"number": n} for n in closes]}}


def classify(issues, prs=()):
    pages = [{"data": {"repository": {"issues": {"nodes": list(issues)}, "pullRequests": {"nodes": list(prs)}}}}]
    return backlog.classify(pages, "sibson", "a/b", NOW, 90)


class ClassifyTest(unittest.TestCase):
    def test_reporter_framing_labels_alone_are_untriaged(self):
        self.assertEqual(classify([issue(1, ["bug"])])["untriaged"], ["1"])

    def test_claude_comment_counts_as_triaged(self):
        c = classify([issue(1, ["bug"], comment("🤖 Claude Code:\n\nlooked at it"))])
        self.assertEqual(c["untriaged"], [])
        self.assertEqual(c["ranked"], ["1"])

    def test_reporter_quoting_claude_is_untriaged(self):
        c = classify([issue(1, ["bug"], comment("🤖 Claude Code: quoted", author="reporter"))])
        self.assertEqual(c["untriaged"], ["1"])

    def test_needs_info_waits_on_reporter(self):
        self.assertEqual(classify([issue(1, ["needs-info"])])["not_ready"], {"reporter": ["1"]})

    def test_enhancement_without_accepted_waits_on_decision(self):
        c = classify([issue(1, ["enhancement", "confirmed"]), issue(2, ["enhancement", "accepted"])])
        self.assertEqual(c["not_ready"], {"decision": ["1"]})
        self.assertEqual(c["ranked"], ["2"])

    def test_old_needs_info_triage_comment_is_quiet(self):
        c = classify([issue(1, ["needs-info"], comment("🤖 Claude Code: which server?", at="2026-08-01T00:00:00Z"))])
        self.assertEqual(c["quiet"], ["1"])

    def test_old_unanswered_maintainer_question_is_quiet_whatever_the_labels(self):
        c = classify([issue(1, ["confirmed"], comment("Which VNC server?", at="2024-06-01T00:00:00Z"))])
        self.assertEqual(c["quiet"], ["1"])

    def test_issue_takes_its_pr_state(self):
        c = classify([issue(1, ["confirmed"]), issue(2, ["confirmed"]), issue(3, ["needs-info"])],
                     [pr(10, closes=[1], rollup="FAILURE"), pr(11, author="sibson", closes=[2]), pr(12, closes=[3])])
        self.assertEqual(c["not_ready"], {"pr-author": ["1"], "own-pr": ["2"]})
        self.assertEqual(c["ranked"], ["3"])
        self.assertEqual(c["open_prs"], ["3"])

    def test_maintainer_reply_after_last_push_is_the_authors_move(self):
        c = classify([], [pr(10, review_at="2026-12-03T00:00:00Z"), pr(11, review_at="2026-12-01T00:00:00Z")])
        self.assertEqual(c["not_ready"], {"pr-author": ["10"]})
        self.assertEqual(c["ranked"], ["11"])
        self.assertEqual(c["open_prs"], ["11"])

    def test_bot_draft_and_own_prs_are_not_items(self):
        c = classify([], [pr(10, author="dependabot"), pr(11, draft=True), pr(12, author="sibson")])
        self.assertEqual((c["ranked"], c["not_ready"]), ([], {}))


PROJECT = """# issue-triage: demo

## Repository

- Slug: `sibson/vncdotool` — `OWNER` = `sibson`, `NAME` = `vncdotool`.
- Maintainer login (`MAINTAINER`): `sibson`.
- Overdue threshold: **60 days**.
- Session name: `demo - Triage`.

## Release

Blockers: issues in milestone `2.1`, or labelled `release-blocker`.
due_months: 4
overdue_months: 8

## Step 6: open PRs

Skim for `foo/bar` and a 30 days slug of maintainer `nobody`.
"""


class ReadProjectTest(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "issue-triage.md"
            path.write_text(text)
            return backlog.read_project(path)

    def test_reads_repository_and_release_facts(self):
        self.assertEqual(self.read(PROJECT), {
            "release_section": True, "repo": "sibson/vncdotool", "maintainer": "sibson", "overdue_days": 60, "session_name": "demo - Triage",
            "blocker_milestone": "2.1", "blocker_label": "release-blocker", "due_months": 4, "overdue_months": 8})

    def test_missing_release_section_sets_no_blocker_rule(self):
        project = self.read(PROJECT.split("## Release")[0])
        self.assertFalse(project["release_section"])
        self.assertNotIn("blocker_label", project)


if __name__ == "__main__":
    unittest.main()
