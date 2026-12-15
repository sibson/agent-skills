import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = store.store_path("sibson/redbeat", self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_path(self):
        self.assertEqual(self.path, self.root / "sibson-redbeat.json")

    def test_missing_file_is_empty_store(self):
        self.assertEqual(
            store.load(self.path),
            {"version": 1, "items": {}, "backfill": {}, "picks": [], "log": []},
        )

    def test_corrupt_file_raises_and_is_untouched(self):
        self.path.write_text("{nope")
        with self.assertRaises(store.StoreError) as cm:
            store.load(self.path)
        self.assertIn(str(self.path), str(cm.exception))
        self.assertEqual(self.path.read_text(), "{nope")

    def test_save_round_trips(self):
        data = store.load(self.path)
        data["items"]["7"] = {"urgency": 3}
        store.save(self.path, data)
        self.assertEqual(store.load(self.path)["items"]["7"], {"urgency": 3})

    def test_save_is_atomic(self):
        self.path.write_text(json.dumps({"version": 1, "items": {"1": {}}}))
        before = self.path.read_text()
        with mock.patch.object(store.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                store.save(self.path, {"version": 1, "items": {}})
        self.assertEqual(self.path.read_text(), before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), [self.path.name])

    def issue(self, **over):
        node = {"number": 7, "updatedAt": "2026-12-01T00:00:00Z", "lastEditedAt": None, "milestone": None,
                "labels": {"nodes": [{"name": "bug"}, {"name": "confirmed"}]},
                "comments": {"nodes": [{"id": "c1"}]},
                "closedByPullRequestsReferences": {"nodes": []}}
        node.update(over)
        return node

    def test_issue_fingerprint_changes_with_what_scoring_reads(self):
        base = store.issue_fingerprint(self.issue())
        for over in ({"labels": {"nodes": [{"name": "bug"}]}},
                     {"milestone": {"title": "2.1"}},
                     {"lastEditedAt": "2026-12-02T00:00:00Z"},
                     {"comments": {"nodes": [{"id": "c1"}, {"id": "c2"}]}},
                     {"closedByPullRequestsReferences": {"nodes": [{"number": 20, "state": "OPEN"}]}}):
            self.assertNotEqual(base, store.issue_fingerprint(self.issue(**over)), over)

    def test_issue_fingerprint_ignores_updated_at_and_label_order(self):
        base = store.issue_fingerprint(self.issue())
        self.assertEqual(base, store.issue_fingerprint(self.issue(updatedAt="2026-12-09T00:00:00Z")))
        self.assertEqual(base, store.issue_fingerprint(
            self.issue(labels={"nodes": [{"name": "confirmed"}, {"name": "bug"}]})))

    def test_pr_fingerprint_changes_with_push_checks_and_review(self):
        def pr(**over):
            node = {"headRefOid": "a", "lastEditedAt": None, "comments": {"nodes": []},
                    "reviews": {"nodes": []},
                    "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": "PENDING"}}}]}}
            node.update(over)
            return node
        base = store.pr_fingerprint(pr())
        self.assertEqual(base, store.pr_fingerprint(pr(updatedAt="later")))
        for over in ({"headRefOid": "b"},
                     {"commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": "SUCCESS"}}}]}},
                     {"reviews": {"nodes": [{"id": "r1"}]}},
                     {"comments": {"nodes": [{"id": "c1"}]}}):
            self.assertNotEqual(base, store.pr_fingerprint(pr(**over)), over)

    def test_needs_scoring_new_and_changed(self):
        data = store.load(self.path)
        data["items"] = {"7": {"fingerprint": "a"}, "9": {"fingerprint": "b"}}
        self.assertEqual(
            store.needs_scoring(data, {"7": "a", "9": "c", "12": "d"}), ["9", "12"]
        )

    def test_prune_drops_closed(self):
        data = store.load(self.path)
        data["items"] = {"7": {}, "9": {}}
        store.prune(data, {"9"})
        self.assertEqual(list(data["items"]), ["9"])

    def score(self, **kw):
        s = {"number": "7", "urgency": 3, "impact": 4, "uncertainty": 2,
             "reason": "r", "fingerprint": "f"}
        s.update(kw)
        return s

    def test_import_writes_items(self):
        data = store.load(self.path)
        store.import_scores(data, [self.score()])
        self.assertEqual(data["items"]["7"]["impact"], 4)
        self.assertEqual(data["items"]["7"]["fingerprint"], "f")

    def test_import_rejects_out_of_range(self):
        data = store.load(self.path)
        with self.assertRaises(store.StoreError):
            store.import_scores(data, [self.score(uncertainty=6)])
        self.assertEqual(data["items"], {})

    def test_import_backfill_keyed_by_as_of(self):
        data = store.load(self.path)
        store.import_scores(data, [self.score(as_of="2026-10-02")])
        self.assertIn("7@2026-10-02", data["backfill"])
        self.assertEqual(data["items"], {})

    def test_record_pick_marks_newest_log_entry(self):
        data = store.load(self.path)
        data["log"] = [
            {"shown": [{"number": "7"}]},
            {"shown": [{"number": "7"}, {"number": "9"}]},
        ]
        store.record_pick(data, "9")
        self.assertEqual(data["log"][1]["picked"], "9")
        self.assertNotIn("picked", data["log"][0])

    def test_record_pick_unknown_number_raises(self):
        data = store.load(self.path)
        data["log"] = [{"shown": [{"number": "7"}]}]
        with self.assertRaises(store.StoreError):
            store.record_pick(data, "9")

    def test_record_pick_empty_log_raises(self):
        with self.assertRaises(store.StoreError):
            store.record_pick(store.load(self.path), "9")

    def test_cli_stale_and_import(self):
        fps = self.root / "fps.json"
        fps.write_text(json.dumps({"7": "f", "9": "g"}))
        scores = self.root / "scores.json"
        scores.write_text(json.dumps([self.score()]))
        args = ["--repo", "sibson/redbeat", "--root", str(self.root)]
        store.main(args + ["import", str(scores)])
        with mock.patch("sys.stdout") as out:
            store.main(args + ["stale", str(fps)])
        printed = "".join(c.args[0] for c in out.write.call_args_list)
        self.assertEqual(json.loads(printed), ["9"])


    def test_update_holds_lock_across_load_and_save(self):
        import fcntl
        with store.update(self.path) as data:
            data["items"]["7"] = {"urgency": 1}
            with open(store.lock_path(self.path), "a") as other:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual(store.load(self.path)["items"]["7"], {"urgency": 1})
        with open(store.lock_path(self.path), "a") as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_update_does_not_save_on_error(self):
        with self.assertRaises(RuntimeError):
            with store.update(self.path) as data:
                data["items"]["7"] = {}
                raise RuntimeError
        self.assertFalse(self.path.exists())


class FingerprintsCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fingerprints_from_graphql_pages(self):
        page = {"data": {"repository": {
            "issues": {"nodes": [
                {"number": 7, "updatedAt": "2026-12-01T00:00:00Z", "comments": {"nodes": [{"id": "c7"}]},
                 "labels": {"nodes": []},
                 "closedByPullRequestsReferences": {"nodes": [{"number": 20, "state": "OPEN"}]}},
                {"number": 8, "updatedAt": "2026-12-02T00:00:00Z", "comments": {"nodes": []},
                 "labels": {"nodes": []}, "closedByPullRequestsReferences": {"nodes": []}}]},
            "pullRequests": {"nodes": [
                {"number": 20, "updatedAt": "2026-12-03T00:00:00Z", "comments": {"nodes": []}}]}}}}
        src = self.root / "gather.json"
        src.write_text(json.dumps([page]))
        store.main(["--repo", "a/b", "--root", str(self.root), "fingerprints", str(src),
                    "--only", "7,20", "--out", str(self.root)])
        fps = json.loads((self.root / "fingerprints.json").read_text())
        updated = json.loads((self.root / "updated.json").read_text())
        self.assertEqual(set(fps), {"7", "20"})
        self.assertEqual(fps["7"], store.fingerprint("", None, None, "c7", "20:OPEN"))
        self.assertEqual(updated, {"7": "2026-12-01T00:00:00Z", "20": "2026-12-03T00:00:00Z"})


if __name__ == "__main__":
    unittest.main()
