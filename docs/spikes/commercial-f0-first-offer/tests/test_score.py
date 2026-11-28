import copy
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import score  # noqa: E402

with open(os.path.join(ROOT, "fixtures", "scoring.json"), encoding="utf-8") as fh:
    FIXTURE = json.load(fh)


def run(fixture):
    return score.report(fixture)


class ScoreTests(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(json.dumps(run(FIXTURE)), json.dumps(run(copy.deepcopy(FIXTURE))))

    def test_weights_sum_and_cli(self):
        self.assertEqual(sum(FIXTURE["weights"].values()), 100)
        buf = io.StringIO()
        with redirect_stdout(buf):
            score.main(["score.py", os.path.join(ROOT, "fixtures", "scoring.json")])
        self.assertIn("ranking_incomplete:", buf.getvalue())

    def test_recomputed_from_fixture(self):
        f = copy.deepcopy(FIXTURE)
        f["weights"] = {"readiness": 0, "value": 0, "time": 100, "margin": 0, "distribution": 0, "legal": 0}
        top = run(f)["ranking"][0]["id"]
        self.assertIn(top, ("diagnostic-audit", "manual-compat-report"))
        self.assertNotEqual(json.dumps(run(f)["ranking"]), json.dumps(run(FIXTURE)["ranking"]))

    def test_sensitivity_covers_every_weight(self):
        rep = run(FIXTURE)
        self.assertEqual(len(rep["sensitivity"]), 2 * len(score.CRITERIA))
        self.assertEqual(rep["top_stable"], all(not s["top_changed"] for s in rep["sensitivity"]))

    def test_unknown_never_raises_lower_bound(self):
        f = copy.deepcopy(FIXTURE)
        cand = next(c for c in f["candidates"] if c["id"] == "assurance-report")
        before = next(r for r in run(f)["ranking"] if r["id"] == "assurance-report")
        cand["scores"]["readiness"] = [None, "unknown"]
        after = next(r for r in run(f)["ranking"] if r["id"] == "assurance-report")
        self.assertLessEqual(after["lower"], before["lower"])
        self.assertGreater(after["upper"], after["lower"])
        self.assertIn("readiness", after["unknown"])

    def test_incomplete_when_unknown_overlaps(self):
        self.assertTrue(run(FIXTURE)["ranking_incomplete"])

    def test_complete_when_all_known_and_distinct(self):
        f = copy.deepcopy(FIXTURE)
        for i, c in enumerate(f["candidates"]):
            for k in score.CRITERIA:
                c["scores"][k] = [i % 6, "MODEL"]
            c["scores"]["readiness"] = [i % 6, "MODEL"]
        f["candidates"] = f["candidates"][:5]
        for i, c in enumerate(f["candidates"]):
            for k in score.CRITERIA:
                c["scores"][k] = [i, "MODEL"]
        self.assertFalse(run(f)["ranking_incomplete"])

    def test_unknown_cost_not_computable(self):
        for m in run(FIXTURE)["margins"]:
            self.assertEqual(m["margin"], "not computable")
        f = copy.deepcopy(FIXTURE)
        c = next(c for c in f["candidates"] if c["id"] == "assurance-report")
        c["costs"] = {"infra": 1, "llm": 2, "support": 3}
        m = next(m for m in run(f)["margins"] if m["id"] == "assurance-report")
        self.assertEqual(m["margin"], 13)

    def test_hard_blocker_regardless_of_score(self):
        f = copy.deepcopy(FIXTURE)
        top = copy.deepcopy(f["candidates"][0])
        top["id"] = "perfect"
        top["scores"] = {k: [5, "MODEL"] for k in score.CRITERIA}
        top["gates"] = [{"id": "merchant-of-record", "resolved": False}]
        f["candidates"].append(top)
        rows = run(f)["ranking"]
        self.assertEqual(rows[0]["id"], "perfect")
        self.assertTrue(rows[0]["launch_blocked"])
        top["gates"][0]["resolved"] = True
        rows = run(f)["ranking"]
        self.assertFalse(next(r for r in rows if r["id"] == "perfect")["launch_blocked"])

    def test_all_fixture_candidates_blocked(self):
        self.assertEqual(len(FIXTURE["candidates"]), 9)
        self.assertTrue(all(r["launch_blocked"] for r in run(FIXTURE)["ranking"]))


if __name__ == "__main__":
    unittest.main()
