import io
import json
import math
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fit_weights
import store


def scored(u, i, c):
    return {"urgency": u, "impact": i, "uncertainty": c}


def synthetic_pairs(true_w, n, seed=0):
    rng = random.Random(seed)
    pairs = []
    for _ in range(n):
        a = [rng.randint(1, 5), rng.randint(1, 5), -rng.randint(1, 5), 0, 0]
        b = [rng.randint(1, 5), rng.randint(1, 5), -rng.randint(1, 5), 0, 0]
        z = sum(w * (x - y) for w, x, y in zip(true_w, a, b))
        pairs.append((a, b) if rng.random() < 1 / (1 + math.exp(-z)) else (b, a))
    return pairs


class FitTest(unittest.TestCase):
    def test_fit_recovers_known_weights(self):
        w = fit_weights.fit(synthetic_pairs([1.0, 0.5, 0.5, 0, 0], 3000))
        self.assertAlmostEqual(w[0] / w[1], 2.0, delta=0.3)
        self.assertAlmostEqual(w[0] / w[2], 2.0, delta=0.3)

    def test_constant_feature_keeps_default(self):
        w = fit_weights.fit(synthetic_pairs([1.0, 0.5, 0.5, 0, 0], 500))
        self.assertEqual(w[3], 5)
        self.assertEqual(w[4], 2)

    def test_weights_non_negative(self):
        w = fit_weights.fit(synthetic_pairs([1.0, -0.5, 0.5, 0, 0], 1000))
        self.assertTrue(all(x >= 0 for x in w))
        self.assertEqual(w[1], 0)

    def test_normalise_sums_to_3_5(self):
        w = fit_weights.normalise([2.0, 1.0, 1.0, 5, 2], varying=[True, True, True, False, False])
        self.assertAlmostEqual(w[0] + w[1] + w[2], 3.5)
        self.assertEqual(w[3:], [5, 2])

    def test_normalise_all_zero_returns_defaults(self):
        self.assertEqual(fit_weights.normalise([0, 0, 0, 5, 2], [True] * 3 + [False] * 2),
                         [1.5, 1, 1, 5, 2])

    def test_accuracy_ties_half(self):
        pairs = [([3, 3, -3, 0, 0], [1, 1, -1, 0, 0]), ([2, 2, -2, 0, 0], [2, 2, -2, 0, 0])]
        self.assertAlmostEqual(fit_weights.accuracy(pairs, [1, 1, 1, 5, 2]), 0.75)


class PairsTest(unittest.TestCase):
    def test_backfill_picks_become_pairs(self):
        data = store.empty()
        data["backfill"] = {"1@d": scored(5, 5, 1), "2@d": scored(1, 1, 5), "3@d": scored(2, 2, 2)}
        data["picks"] = [{"pick": 1, "pick_time": "2026-10-01T00:00:00Z", "key": "1@d",
                          "candidates": [{"number": 2, "key": "2@d"}, {"number": 3, "key": "3@d"},
                                         {"number": 4, "key": "4@d"}]}]
        groups = fit_weights.groups([data])
        self.assertEqual(len(groups), 1)
        t, pairs = groups[0]
        self.assertEqual(t, "2026-10-01T00:00:00Z")
        self.assertEqual(pairs[0], ([5, 5, -1, 0, 0], [1, 1, -5, 0, 0]))
        self.assertEqual(len(pairs), 2)

    def test_log_picks_become_pairs(self):
        data = store.empty()
        data["log"] = [
            {"at": "2026-12-20T00:00:00+00:00", "picked": "9", "shown": [
                {"number": "7", **scored(4, 4, 2), "blocker": 0, "open_pr": 1},
                {"number": "9", **scored(2, 2, 4), "blocker": 1, "open_pr": 0}]},
            {"at": "2026-12-21T00:00:00+00:00", "shown": [{"number": "7", **scored(4, 4, 2),
                                                          "blocker": 0, "open_pr": 0}]},
        ]
        groups = fit_weights.groups([data])
        self.assertEqual(groups, [("2026-12-20T00:00:00+00:00",
                                   [([2, 2, -4, 1, 0], [4, 4, -2, 0, 1])])])


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_store(self, train_prefers_uncertain):
        data = store.empty()
        rng = random.Random(1)
        for g in range(12):
            keys = []
            for k in range(6):
                key = f"{g * 10 + k}@d"
                data["backfill"][key] = scored(rng.randint(1, 5), rng.randint(1, 5), rng.randint(1, 5))
                keys.append(key)
            sign = 1 if train_prefers_uncertain and g < 9 else -1
            best = max(keys, key=lambda k: sign * data["backfill"][k]["uncertainty"])
            data["picks"].append({"pick": int(best.split("@")[0]), "key": best,
                                  "pick_time": f"2026-10-{g + 1:02d}T00:00:00Z",
                                  "candidates": [{"number": int(k.split("@")[0]), "key": k}
                                                 for k in keys if k != best]})
        store.save(store.store_path("sibson/redbeat", self.root), data)

    def run_cli(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            fit_weights.main(["--root", str(self.root), *extra])
        return out.getvalue()

    def test_writes_only_if_better(self):
        self.write_store(train_prefers_uncertain=True)
        out = self.run_cli()
        self.assertIn("kept defaults", out)
        self.assertFalse((self.root / "weights.json").exists())

    def test_writes_when_better(self):
        self.write_store(train_prefers_uncertain=False)
        out = self.run_cli()
        self.assertIn("wrote", out)
        w = json.loads((self.root / "weights.json").read_text())
        self.assertEqual(set(w), {"U", "I", "C", "B", "P"})

    def test_dry_run_never_writes(self):
        self.write_store(train_prefers_uncertain=False)
        self.run_cli("--dry-run")
        self.assertFalse((self.root / "weights.json").exists())


if __name__ == "__main__":
    unittest.main()
