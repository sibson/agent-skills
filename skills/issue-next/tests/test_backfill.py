import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import backfill
import store

ISSUES = json.loads((Path(__file__).parent / "fixtures" / "issues.json").read_text())
BY_NUMBER = {i["number"]: i for i in ISSUES}


class PickTimeTest(unittest.TestCase):
    def test_pick_time_merged_pr_by_maintainer_is_pr_open(self):
        self.assertEqual(backfill.pick_time(BY_NUMBER[10], "sibson"), "2026-10-01T00:00:00Z")

    def test_pick_time_contributor_pr_is_merge(self):
        self.assertEqual(backfill.pick_time(BY_NUMBER[14], "sibson"), "2026-12-01T00:00:00Z")

    def test_pick_time_commit(self):
        self.assertEqual(backfill.pick_time(BY_NUMBER[11], "sibson"), "2026-11-09T00:00:00Z")

    def test_not_planned_is_not_a_pick(self):
        self.assertIsNone(backfill.pick_time(BY_NUMBER[12], "sibson"))

    def test_unmerged_pr_close_is_not_a_pick(self):
        self.assertIsNone(backfill.pick_time(BY_NUMBER[13], "sibson"))

    def test_open_issue_is_not_a_pick(self):
        self.assertIsNone(backfill.pick_time(BY_NUMBER[15], "sibson"))


class OpenAtTest(unittest.TestCase):
    def test_open_at_excludes_closed_and_future(self):
        got = {i["number"] for i in backfill.open_at(ISSUES, "2026-10-12T00:00:00Z", exclude=11)}
        self.assertEqual(got, {12, 13, 14, 15})

    def test_state_key_uses_newest_comment_before_t(self):
        self.assertEqual(backfill.state_key(BY_NUMBER[14], "2026-10-01T00:00:00Z"), "14@2025-02-01")
        self.assertEqual(backfill.state_key(BY_NUMBER[14], "2026-11-01T00:00:00Z"), "14@2026-10-20")

    def test_state_key_dedupes_unchanged_issue(self):
        a = backfill.state_key(BY_NUMBER[12], "2026-09-10T00:00:00Z")
        b = backfill.state_key(BY_NUMBER[12], "2026-10-12T00:00:00Z")
        self.assertEqual(a, b)
        self.assertEqual(a, "12@2026-07-01")


class WorklistTest(unittest.TestCase):
    def test_worklist_picks_since(self):
        wl = backfill.worklist(ISSUES, store.empty(), "2026-09-01", "sibson")
        self.assertEqual([p["pick"] for p in wl["picks"]], [10, 11, 14])

    def test_worklist_candidates_include_pick(self):
        wl = backfill.worklist(ISSUES, store.empty(), "2026-09-01", "sibson")
        first = wl["picks"][0]
        self.assertEqual(first["key"], "10@2026-08-02")
        self.assertNotIn(10, [c["number"] for c in first["candidates"]])

    def test_worklist_to_score_deduplicated(self):
        wl = backfill.worklist(ISSUES, store.empty(), "2026-09-01", "sibson")
        keys = [k["key"] for k in wl["to_score"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("12@2026-07-01", keys)

    def test_worklist_skips_already_scored(self):
        data = store.empty()
        data["backfill"]["12@2026-07-01"] = {"urgency": 1, "impact": 1, "uncertainty": 1}
        wl = backfill.worklist(ISSUES, data, "2026-09-01", "sibson")
        self.assertNotIn("12@2026-07-01", [k["key"] for k in wl["to_score"]])

    def test_to_score_carries_as_of_cutoff(self):
        wl = backfill.worklist(ISSUES, store.empty(), "2026-09-01", "sibson")
        entry = next(k for k in wl["to_score"] if k["key"] == "14@2025-02-01")
        self.assertEqual(entry["number"], 14)
        self.assertEqual(entry["as_of"], "2025-02-01")
        self.assertEqual(entry["before"], "2026-10-01T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
