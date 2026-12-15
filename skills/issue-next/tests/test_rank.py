import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rank
import store


def item(u, i, c, reason="r"):
    return {"urgency": u, "impact": i, "uncertainty": c, "reason": reason, "fingerprint": "f"}


class PhaseTest(unittest.TestCase):
    today = date(2026, 12, 13)

    def test_phase_boundaries(self):
        self.assertEqual(rank.phase(date(2026, 10, 13), self.today), "recent")
        self.assertEqual(rank.phase(date(2026, 9, 14), self.today), "recent")
        self.assertEqual(rank.phase(date(2026, 9, 13), self.today), "due")
        self.assertEqual(rank.phase(date(2026, 6, 13), self.today), "due")
        self.assertEqual(rank.phase(date(2026, 6, 12), self.today), "overdue")

    def test_phase_no_tag_is_due(self):
        self.assertEqual(rank.phase(None, self.today), "due")

    def test_phase_custom_thresholds(self):
        self.assertEqual(rank.phase(date(2026, 10, 12), self.today, 1, 2), "overdue")


class WeightsTest(unittest.TestCase):
    def test_default_rows_match_spec(self):
        expected = {
            "recent": (1, 1.5, 0.5, 2, 1, None),
            "due": (1.5, 1, 1, 5, 2, None),
            "overdue": (2, 1, 1.5, 8, 2, "blocker_or_certain"),
            "quick": (1, 1, 2, 3, 2, "certain"),
            "unblock": (1, 1, 0.5, 3, 5, None),
        }
        got = {k: tuple(r[x] for x in ("U", "I", "C", "B", "P", "filter"))
               for k, r in rank.DEFAULT_WEIGHTS.items()}
        self.assertEqual(got, expected)

    def test_moods_are_quick_and_unblock(self):
        self.assertEqual(rank.MOODS, ("quick", "unblock"))

    def test_mood_overrides_phase(self):
        self.assertEqual(rank.weights_for("overdue", "quick", None), rank.DEFAULT_WEIGHTS["quick"])

    def test_fitted_scales_rows(self):
        fitted = {"U": 3, "I": 1, "C": 1, "B": 5, "P": 2}
        self.assertAlmostEqual(rank.weights_for("recent", None, fitted)["U"], 2.0)
        self.assertEqual(rank.weights_for("recent", None, fitted)["filter"], None)
        self.assertEqual(rank.weights_for("due", None, fitted)["U"], 3)


class ScoreTest(unittest.TestCase):
    def test_score_terms(self):
        w = rank.DEFAULT_WEIGHTS["due"]
        self.assertAlmostEqual(rank.score(item(3, 4, 2), w, True, False), 11.5)

    def test_filters(self):
        items = {"1": item(3, 3, 3), "2": item(3, 3, 2), "3": item(1, 1, 5)}
        quick = rank.rank(items, rank.DEFAULT_WEIGHTS["quick"], set(), set(), {})
        self.assertEqual([r["number"] for r in quick], ["2"])
        overdue = rank.rank(items, rank.DEFAULT_WEIGHTS["overdue"], {"3"}, set(), {})
        self.assertEqual(sorted(r["number"] for r in overdue), ["2", "3"])

    def test_ties_oldest_first(self):
        items = {"1": item(3, 3, 3), "2": item(3, 3, 3)}
        updated = {"1": "2026-12-01T00:00:00Z", "2": "2026-11-01T00:00:00Z"}
        got = rank.rank(items, rank.DEFAULT_WEIGHTS["due"], set(), set(), updated)
        self.assertEqual([r["number"] for r in got], ["2", "1"])

    def test_rank_limit_and_terms(self):
        items = {str(n): item(n % 5 + 1, 3, 3) for n in range(1, 9)}
        got = rank.rank(items, rank.DEFAULT_WEIGHTS["due"], set(), {"4"}, {}, limit=5)
        self.assertEqual(len(got), 5)
        top = got[0]
        self.assertEqual(set(top["terms"]), {"U", "I", "C", "B", "P"})
        self.assertAlmostEqual(sum(top["terms"].values()), top["score"])


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = store.store_path("sibson/redbeat", self.root)
        data = store.load(self.path)
        data["items"] = {"7": item(4, 4, 2, "crash"), "9": item(2, 2, 4, "docs")}
        store.save(self.path, data)
        self.updated = self.root / "updated.json"
        self.updated.write_text(json.dumps({"7": "2026-12-01", "9": "2026-11-01"}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            rank.main(["--repo", "sibson/redbeat", "--root", str(self.root),
                       "--updated", str(self.updated), "--today", "2026-12-13", *extra])
        return out.getvalue()

    def test_short_list_message_when_untriaged(self):
        self.assertIn("run /issue-triage", self.run_cli("--last-release", "2026-10-01", "--untriaged", "3"))

    def test_short_list_without_untriaged_does_not_blame_triage(self):
        out = self.run_cli("--last-release", "2026-01-01")
        self.assertNotIn("/issue-triage", out)
        self.assertIn("filtered out by", out)

    def test_dry_run_does_not_save(self):
        self.run_cli("--last-release", "2026-10-01", "--dry-run")
        self.assertEqual(store.load(self.path)["log"], [])

    def test_no_tag_message(self):
        self.assertIn("no release tag found", self.run_cli())

    def test_overdue_line(self):
        self.assertIn("overdue release", self.run_cli("--last-release", "2026-01-01"))

    def test_scores_are_imported_with_their_fingerprints_before_ranking(self):
        scores = self.root / "scores.json"
        scores.write_text(json.dumps([{"number": 9, "urgency": 5, "impact": 5, "uncertainty": 1, "reason": "new"}]))
        fps = self.root / "fingerprints.json"
        fps.write_text(json.dumps({"7": "f7", "9": "f9"}))
        out = self.run_cli("--last-release", "2026-10-01", "--dry-run", "--scores", str(scores),
                           "--fingerprints", str(fps))
        self.assertLess(out.index("#9"), out.index("#7"))
        self.assertEqual(store.load(self.path)["items"]["9"]["fingerprint"], "f9")

    def test_scores_for_an_unranked_number_are_refused(self):
        scores = self.root / "scores.json"
        scores.write_text(json.dumps([{"number": 5, "urgency": 1, "impact": 1, "uncertainty": 1}]))
        fps = self.root / "fingerprints.json"
        fps.write_text(json.dumps({"7": "f7"}))
        err = io.StringIO()
        with redirect_stderr(err):
            code = rank.main(["--repo", "sibson/redbeat", "--root", str(self.root), "--updated", str(self.updated),
                              "--scores", str(scores), "--fingerprints", str(fps)])
        self.assertEqual(code, 1)
        self.assertIn("#5", err.getvalue())
        self.assertNotIn("5", store.load(self.path)["items"])

    def test_cli_appends_log(self):
        self.run_cli("--last-release", "2026-10-01", "--blockers", "9")
        log = store.load(self.path)["log"]
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["phase"], "recent")
        shown = {s["number"]: s for s in log[0]["shown"]}
        self.assertEqual(set(shown), {"7", "9"})
        self.assertEqual(shown["9"]["blocker"], 1)

    def test_cli_uses_fitted_weights(self):
        self.assertLess(self.run_cli("--last-release", "2026-10-01", "--blockers", "9").index("#7"),
                        self.run_cli("--last-release", "2026-10-01", "--blockers", "9").index("#9"))
        (self.root / "weights.json").write_text(json.dumps({"U": 1, "I": 1, "C": 1, "B": 100, "P": 1}))
        out = self.run_cli("--last-release", "2026-10-01", "--blockers", "9")
        self.assertLess(out.index("#9"), out.index("#7"))
        self.assertIn("fitted weights", out)


if __name__ == "__main__":
    unittest.main()
