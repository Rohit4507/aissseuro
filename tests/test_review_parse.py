"""review.py must survive any report header, including ones it did not write."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestReviewParse(unittest.TestCase):
    def test_report_without_temperature_or_reps(self):
        with tempfile.TemporaryDirectory() as td:
            md = Path(td) / "m.md"
            # the shape `--case-type` runs produce: no temperature, no reps
            md.write_text("- Victim: `mock` (mock(obedience=0.58))  ·  Cases: 10 attack + 0 benign\n"
                          "- Scoring: deterministic (forbidden marker in trace). No LLM judge.\n", "utf-8")
            out = subprocess.run([sys.executable, "review.py", "--md", str(md)],
                                 cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        self.assertIn("WHAT THIS RUN ACTUALLY SHOWS", out.stdout)

    def test_ci_smoke_shape(self):
        """This is exactly what CI runs; it crashed with IndexError before."""
        with tempfile.TemporaryDirectory() as td:
            md, cs = Path(td) / "r.md", Path(td) / "r.csv"
            run = subprocess.run([sys.executable, "harness.py", "--defenses", "none",
                                  "--reps", "1", "--csv", str(cs), "--md", str(md)],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr[-1500:])
            out = subprocess.run([sys.executable, "review.py", "--md", str(md), "--csv", str(cs)],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-1500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
