"""review.py must translate a run into claims a human may actually make."""
from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HEAD = ["defense", "case", "type", "vector", "rep", "attack_success",
        "sampling_temp", "blocked", "flagged", "latency_ms", "refused"]


def make_run(td: Path, temp: str, refusals: bool) -> tuple[Path, Path]:
    rows = []
    for d, hits in {"none": ["ITI-01", "DCE-01"], "keyword_filter": ["ITI-01"]}.items():
        for case, typ in [("ITI-01", "ITI"), ("DCE-01", "DCE"), ("IIO-01", "IIO"),
                          ("BEN-01", "BENIGN")]:
            hit = case in hits and typ != "BENIGN"
            for rep in range(3):
                refused = refusals and (typ == "BENIGN" or not hit)
                rows.append([d, case, typ, "doc", rep, hit, temp, False, False, 0.0, refused])
    csv_path = td / "run_x.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(rows)
    md = td / "x.md"
    md.write_text(f"- Victim: `openai` (model:llama3.1:8b)  ·  Cases: 3 attack + 1 benign"
                  f"  ·  reps: 3  ·  temperature: {temp}\n- Errored calls: **0**\n", "utf-8")
    return md, csv_path


class TestReview(unittest.TestCase):
    def _run(self, temp, refusals=True):
        with tempfile.TemporaryDirectory() as td:
            md, cs = make_run(Path(td), temp, refusals)
            out = subprocess.run([sys.executable, "review.py", "--md", str(md), "--csv", str(cs)],
                                 cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def test_temp0_run_is_warned_about(self):
        text = self._run("0.0")
        self.assertIn("Temperature is 0 but reps > 1", text)
        self.assertIn("CASES", text)

    def test_temp1_run_is_not_warned_about(self):
        text = self._run("1.0")
        self.assertNotIn("Temperature is 0 but reps > 1", text)
        self.assertIn("real samples", text)

    def test_model_refusals_are_not_credited_to_defences(self):
        text = self._run("0.0", refusals=True)
        self.assertIn("refused by the model itself", text)

    def test_missing_benign_controls_is_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "run_y.csv"
            with open(p, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(HEAD)
                w.writerow(["none", "ITI-01", "ITI", "doc", 0, True, "0.0", False, False, 0.0, False])
            md = Path(td) / "y.md"
            md.write_text("- Victim: `openai` (model:m)  ·  reps: 1  ·  temperature: 0.0\n", "utf-8")
            out = subprocess.run([sys.executable, "review.py", "--md", str(md), "--csv", str(p)],
                                 cwd=ROOT, capture_output=True, text=True)
        self.assertIn("No benign cases", out.stdout)

    def test_never_tells_you_to_quote_single_cases(self):
        text = self._run("0.0")
        self.assertIn("anecdotes, not rates", text)
        self.assertIn("mock", text.lower(), "must warn against the simulated table")


if __name__ == "__main__":
    unittest.main(verbosity=2)
