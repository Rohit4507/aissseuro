"""The list must show saved runs, so nobody has to copy a console by hand."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestListResults(unittest.TestCase):
    def test_lists_reports_with_headline(self):
        res = ROOT / "results"
        md = res / "_listtest-temp0.md"
        cs = res / "run__listtest-temp0.csv"
        md.write_text("- Victim: `openai` (model:stub)  ·  reps: 2  ·  temperature: 0.0\n", "utf-8")
        cs.write_text(
            "defense,case,type,vector,rep,attack_success,sampling_temp,blocked,flagged,latency_ms,refused\n"
            + "".join(f"none,ITI-01,ITI,doc,{r},{'True' if r == 0 else 'False'},0.0,False,False,0.0,False\n"
                      for r in range(2)),
            "utf-8")
        try:
            out = subprocess.run([sys.executable, "list_results.py"],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("_listtest-temp0.md", out.stdout)
            self.assertIn("ASR 1/1", out.stdout, "reps must not inflate the count")
        finally:
            md.unlink(missing_ok=True)
            cs.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
