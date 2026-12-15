import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import triage_queue  # noqa: E402


def pr(number, author="contrib", kind="User", draft=False, pushed="2026-12-02T00:00:00Z", replies=(),
       rollup=None, files=("a.py",)):
    return {"number": number, "title": f"pr {number}", "isDraft": draft, "mergeable": "MERGEABLE",
            "headRefOid": "sha", "authorAssociation": "CONTRIBUTOR", "author": {"__typename": kind, "login": author},
            "closingIssuesReferences": {"nodes": []},
            "files": {"nodes": [{"path": f, "additions": 1, "deletions": 0} for f in files]},
            "commits": {"nodes": [{"commit": {"committedDate": pushed, "statusCheckRollup": rollup}}]},
            "comments": {"nodes": [{"author": {"login": "sibson"}, "createdAt": at} for at in replies]},
            "reviews": {"nodes": []}}


def waiting(*prs):
    with mock.patch.object(triage_queue, "diff", return_value={"diff": "", "diff_truncated": False}):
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
