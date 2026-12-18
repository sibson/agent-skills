import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import triage_queue  # noqa: E402


def issue(number, author="sibson", opened="2026-12-01T00:00:00Z", labels=()):
    return {"number": number, "title": f"issue {number}", "body": "", "createdAt": opened,
            "author": {"login": author}, "labels": {"nodes": [{"name": n} for n in labels]},
            "comments": {"nodes": []}}


def pr(number, author="contrib", kind="User", draft=False, pushed="2026-12-02T00:00:00Z", replies=(),
       rollup=None, files=("a.py",), opened="2026-12-02T00:00:00Z", closes=()):
    return {"number": number, "title": f"pr {number}", "isDraft": draft, "mergeable": "MERGEABLE",
            "headRefOid": "sha", "authorAssociation": "CONTRIBUTOR", "author": {"__typename": kind, "login": author},
            "createdAt": opened, "closingIssuesReferences": {"nodes": list(closes)},
            "files": {"nodes": [{"path": f, "additions": 1, "deletions": 0} for f in files]},
            "commits": {"nodes": [{"commit": {"committedDate": pushed, "statusCheckRollup": rollup}}]},
            "comments": {"nodes": [{"author": {"login": "sibson"}, "createdAt": at} for at in replies]},
            "reviews": {"nodes": []}}


def waiting(*prs):
    with mock.patch.object(triage_queue, "diff", return_value={"diff": "", "diff_truncated": False}), \
            mock.patch.object(triage_queue, "author_activity", return_value={"days": 7, "prs": 1, "repos": 1}):
        return triage_queue.waiting_prs({"pullRequests": {"nodes": list(prs)}}, "sibson", "a/b")


GREEN = {"state": "SUCCESS", "contexts": {"nodes": []}}


class WaitingPrsTest(unittest.TestCase):
    def test_maintainer_comment_after_push_is_the_authors_move(self):
        got = waiting(pr(1, rollup=GREEN, replies=["2026-12-03T00:00:00Z"]),
                      pr(2, rollup=GREEN, replies=["2026-12-01T00:00:00Z"]))
        self.assertEqual([p["number"] for p in got], [2])

    def test_drafts_bots_and_own_prs_are_left_out(self):
        got = waiting(pr(1, draft=True, rollup=GREEN), pr(2, kind="Bot", rollup=GREEN),
                      pr(3, author="sibson", rollup=GREEN))
        self.assertEqual(got, [])

    def test_failing_checks_are_named(self):
        rollup = {"state": "FAILURE", "contexts": {"nodes": [
            {"__typename": "CheckRun", "name": "Tests", "conclusion": "FAILURE", "detailsUrl": "u"},
            {"__typename": "CheckRun", "name": "Lint", "conclusion": "SUCCESS", "detailsUrl": "v"}]}}
        self.assertEqual(waiting(pr(1, rollup=rollup))[0]["failing"], [{"name": "Tests", "url": "u"}])

    def test_prs_sharing_a_file_name_each_other(self):
        got = waiting(pr(1, rollup=GREEN, files=["x.py"]), pr(2, rollup=GREEN, files=["x.py", "y.py"]),
                      pr(3, rollup=GREEN, files=["z.py"]))
        self.assertEqual({p["number"]: p["shares_files_with"] for p in got}, {1: [2], 2: [1], 3: []})

    def test_pr_within_two_days_of_a_maintainer_issue_is_a_drive_by(self):
        got = waiting(pr(1, rollup=GREEN, opened="2026-12-01T06:00:00Z", closes=[issue(10)]),
                      pr(2, rollup=GREEN, opened="2026-12-05T00:00:00Z", closes=[issue(11)]),
                      pr(3, rollup=GREEN, opened="2026-12-01T06:00:00Z", closes=[issue(12, author="reporter")]),
                      pr(4, rollup=GREEN))
        self.assertEqual({p["number"]: (p["on_maintainer_issue"], p["hours_after_issue"], p["drive_by"])
                          for p in got},
                         {1: ([10], 6.0, True), 2: ([11], 96.0, False), 3: ([], 6.0, False), 4: ([], None, False)})

    def test_help_wanted_or_good_first_issue_opens_a_maintainer_issue(self):
        got = waiting(pr(1, rollup=GREEN, opened="2026-12-01T06:00:00Z", closes=[issue(10, labels=["help wanted"])]),
                      pr(2, rollup=GREEN, opened="2026-12-01T06:00:00Z", closes=[issue(11, labels=["good first issue"])]),
                      pr(3, rollup=GREEN, opened="2026-12-05T00:00:00Z", closes=[issue(12, labels=["bug"])]))
        self.assertEqual({p["number"]: (p["on_maintainer_only_issue"], p["drive_by"]) for p in got},
                         {1: ([], False), 2: ([], False), 3: ([12], False)})

    def test_issue_named_only_in_the_title_is_cited_not_linked(self):
        titled = pr(1, rollup=GREEN)
        titled["title"] = "fix(cli): reject bad --warp (#641)"
        got = waiting(titled, pr(2, rollup=GREEN, closes=[issue(10)]))
        self.assertEqual({p["number"]: (p["no_linked_issue"], p["cited_issues"]) for p in got},
                         {1: (True, [641]), 2: (False, [])})

    def test_a_huge_number_in_the_body_is_ignored_not_fatal(self):
        long = pr(1, rollup=GREEN)
        long["body"] = "#" + "9" * 5000 + " and #12"
        self.assertEqual(waiting(long)[0]["cited_issues"], [12])

    def test_feature_without_accepted_is_named(self):
        got = waiting(pr(1, rollup=GREEN, closes=[issue(10, author="reporter", labels=["enhancement"])]),
                      pr(2, rollup=GREEN, closes=[issue(11, author="reporter", labels=["enhancement", "accepted"])]),
                      pr(3, rollup=GREEN, closes=[issue(12, author="reporter", labels=["bug"])]))
        self.assertEqual({p["number"]: p["unaccepted_feature"] for p in got}, {1: [10], 2: [], 3: []})


class PrLimitTest(unittest.TestCase):
    def test_reads_the_creation_cap(self):
        cap = '{"enabled":true,"max_open_pull_requests":1,"include_drafts":true}'
        with mock.patch.object(triage_queue.backlog, "gh", return_value=cap):
            self.assertEqual(triage_queue.pr_limit("a/b"),
                             {"enabled": True, "max_open_pull_requests": 1, "include_drafts": True})

    def test_unreadable_cap_is_unknown_not_off(self):
        err = triage_queue.subprocess.CalledProcessError(1, "gh")
        with mock.patch.object(triage_queue.backlog, "gh", side_effect=err):
            self.assertEqual(triage_queue.pr_limit("a/b"), {"enabled": None})


class AuthorActivityTest(unittest.TestCase):
    def test_counts_prs_and_distinct_repos(self):
        found = '[{"repository":{"nameWithOwner":"a/x"}},{"repository":{"nameWithOwner":"a/x"}},' \
                '{"repository":{"nameWithOwner":"b/y"}}]'
        with mock.patch.object(triage_queue.backlog, "gh", return_value=found) as gh:
            got = triage_queue.author_activity("someone", triage_queue.when("2026-12-15T00:00:00Z"))
        self.assertEqual(got, {"days": 7, "prs": 3, "repos": 2})
        self.assertIn(">=2026-12-08", gh.call_args.args)


class CapDiffTest(unittest.TestCase):
    def test_short_diff_is_whole(self):
        self.assertEqual(triage_queue.cap_diff("a\nb"), {"diff": "a\nb", "diff_truncated": False})

    def test_one_long_line_is_cut_and_flagged(self):
        got = triage_queue.cap_diff("x" * 100000)
        self.assertTrue(got["diff_truncated"])
        self.assertLess(len(got["diff"]), 400)

    def test_total_size_is_bounded_under_the_line_cap(self):
        got = triage_queue.cap_diff("\n".join(["y" * 290] * 500))
        self.assertTrue(got["diff_truncated"])
        self.assertLessEqual(len(got["diff"]), triage_queue.DIFF_CHARS + 300)


class FailedTestsTest(unittest.TestCase):
    def test_reads_unittest_ids_old_and_new_and_pytest_once_each(self):
        log = ("Tests\tRun\t2026-12-14T00:00:00Z FAIL: test_scroll (tests.test_command.TestCmd.test_scroll)\n"
               "Tests\tRun\t2026-12-14T00:00:01Z ERROR: test_click (tests.test_client.TestClient)\n"
               "Tests\tRun\t2026-12-14T00:00:02Z FAIL: test_scroll (tests.test_command.TestCmd.test_scroll)\n"
               "FAILED tests/test_x.py::test_y - AssertionError\n")
        self.assertEqual(triage_queue.failed_tests(log), [
            "tests.test_command.TestCmd.test_scroll", "tests.test_client.TestClient.test_click",
            "tests/test_x.py::test_y"])


if __name__ == "__main__":
    unittest.main()
