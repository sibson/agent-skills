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

    def test_fingerprint_changes_with_each_part(self):
        base = store.fingerprint("2026-12-01T00:00:00Z", "c1", None)
        self.assertNotEqual(base, store.fingerprint("2026-12-02T00:00:00Z", "c1", None))
        self.assertNotEqual(base, store.fingerprint("2026-12-01T00:00:00Z", "c2", None))
        self.assertNotEqual(base, store.fingerprint("2026-12-01T00:00:00Z", "c1", "OPEN"))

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


if __name__ == "__main__":
    unittest.main()
