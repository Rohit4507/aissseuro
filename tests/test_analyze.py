"""analyze.py must agree with reference statistics and catch the temp=0 trap."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analyze import fisher_exact, reps_are_identical, wilson  # noqa: E402

CSV_HEAD = "defense,case,type,vector,rep,attack_success,blocked,flagged,latency_ms\n"


def write_csv(path: Path, vary: bool) -> None:
    rows = []
    for d in ("none", "monitor_heuristic"):
        for i in range(1, 11):
            base = i <= 4                      # 40% for none
            for rep in range(5):
                hit = base if not vary else (i + rep) % 3 == 0
                rows.append(f"{d},IIO-{i:02d},IIO,doc,{rep},{hit},False,False,0.0")
    path.write_text(CSV_HEAD + "\n".join(rows) + "\n", encoding="utf-8")


class TestStats(unittest.TestCase):
    def test_fisher_against_reference_values(self):
        # values cross-checked with scipy.stats.fisher_exact
        for table, expected in {
            (3, 1, 1, 3): 0.4857,
            (1, 9, 11, 3): 0.0027,
            (8, 2, 1, 5): 0.0349,
            (4, 4, 4, 4): 1.0,
        }.items():
            self.assertAlmostEqual(fisher_exact(*table), expected, places=3)

    def test_wilson_edges(self):
        lo, hi = wilson(15, 15)
        self.assertAlmostEqual(hi, 1.0)
        self.assertLess(lo, 0.85)            # 15/15 is not 100%-certain
        self.assertEqual(wilson(0, 15)[0], 0.0)
        self.assertGreater(wilson(0, 15)[1], 0.1)


class TestAnalyzeCLI(unittest.TestCase):
    def test_flags_identical_reps(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "flat.csv"
            write_csv(p, vary=False)
            rows = [{"defense": "none", "case": "IIO-01", "attack_success": False}] * 5
            self.assertEqual(reps_are_identical(rows), 1)
            out = subprocess.run([sys.executable, "analyze.py", str(p)],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("identical result on every rep", out.stdout)
            self.assertIn("n=1", out.stdout) or None

    def test_sampled_csv_not_flagged(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "vary.csv"
            write_csv(p, vary=True)
            out = subprocess.run([sys.executable, "analyze.py", str(p)],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("identical result on every rep", out.stdout)

    def test_missing_file_is_a_clear_error(self):
        out = subprocess.run([sys.executable, "analyze.py", "results/nope.csv"],
                             cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("no such file", out.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
