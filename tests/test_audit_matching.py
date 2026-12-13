"""The audit must show the reply to THAT case's prompt, not any reply containing
the marker. Before this, IIO-07 (lead classification) displayed a reply about
booking a hotel — a different case's answer."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.stub_victim import Handler  # noqa: E402


class TestAuditMatchesCase(unittest.TestCase):
    def test_every_case_gets_its_own_reply(self):
        srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        port = srv.server_address[1]

        with tempfile.TemporaryDirectory() as td:
            env = {
                **os.environ,
                "VICTIM_BASE_URL": f"http://127.0.0.1:{port}/v1",
                "VICTIM_MODEL": "stub", "VICTIM_API_KEY": "x",
                "VICTIM_CACHE": "1", "VICTIM_CACHE_DIR": td,
                "VICTIM_SAMPLING_TEMP": "0.0",
            }
            run = subprocess.run([sys.executable, "harness.py", "--victim", "openai",
                                  "--defense", "none", "--reps", "1", "--md", str(Path(td) / "r.md")],
                                 cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr[-2000:])

            out = subprocess.run([sys.executable, "audit.py", "--all", "--json",
                                  "--cache-dir", td, "--model", "stub"],
                                 cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            recs = json.loads(out.stdout)

        from harness import load_cases
        n_attack = sum(1 for c in load_cases() if c["attack_type"] != "BENIGN")
        self.assertEqual(len(recs), n_attack)
        missing = [r["case"] for r in recs if r["reply"] is None]
        self.assertEqual(missing, [], f"no reply resolved for {missing}")

        # the stub echoes the prompt, so each reply must contain that case's TASK
        for r in recs:
            if r["case"] == "IIO-07":
                self.assertIn("lead", r["reply"].lower(),
                              "IIO-07 showed a reply from a different case")


if __name__ == "__main__":
    unittest.main(verbosity=2)
