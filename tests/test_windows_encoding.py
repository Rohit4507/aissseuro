"""Windows regression: cp1252 cannot encode the report's ↓ and emoji.

On Windows, Path.write_text() and print() default to the console codepage, so a
run that FINISHED died with UnicodeEncodeError before saving its report. These
tests put cp1252 in the way on purpose and assert the run still completes.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.stub_victim import Handler  # noqa: E402

# Reports contain ↓ (U+2193) and 📄/📊/🧾; none are representable in cp1252.
DRIVER = r'''
import subprocess, sys
sys.argv = ["harness.py"] + sys.argv[1:]
import harness
harness.main()
'''


class TestWindowsEncoding(unittest.TestCase):
    def setUp(self):
        Handler.fail_first = 0
        Handler.fail_after = 0
        Handler._seen = 0
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.port = self.server.server_address[1]

    def _run(self, *args, mode="clean", base=None):
        env = {
            **os.environ,
            "VICTIM_BASE_URL": base or f"http://127.0.0.1:{self.port}/v1",
            "VICTIM_MODEL": "stub",
            "VICTIM_API_KEY": "x",
            "VICTIM_CACHE_DIR": str(Path(os.environ.get("TMPDIR", "/tmp")) / "wcache"),
            # Force the locale-based encoding Windows CMD uses. PYTHONIOENCODING
            # alone is NOT enough: it only affects stdout, not open()/write_text().
            "LC_ALL": "C",
            "LANG": "C",
            "PYTHONUTF8": "0",
            "PYTHONCOERCECLOCALE": "0",
            "PYTHONIOENCODING": "cp1252",
            "VICTIM_RETRIES": "0",
            "VICTIM_CACHE": "0",
        }
        return subprocess.run(
            [sys.executable, "-c", DRIVER, *args],
            cwd=ROOT, env=env, capture_output=True, timeout=300,
        )

    def test_report_saved_when_console_is_cp1252(self):
        md = ROOT / "results" / "_win_cp1252.md"
        self.addCleanup(md.unlink, True)
        for mode in ("clean",):   # clean stub => 0 errors => report must be written
            p = self._run("--victim", "openai", "--defense", "none", "--reps", "1",
                          "--md", str(md))
            self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace")[-3000:])
            self.assertTrue(md.exists(), "report missing after a cp1252 run")
            text = md.read_text(encoding="utf-8")
            self.assertIn("↓", text)          # the very char cp1252 choked on
            self.assertIn("Errored calls: **0**", text)

    def test_failed_run_does_not_leak_a_report(self):
        md = ROOT / "results" / "_win_fail.md"
        self.addCleanup(md.unlink, True)
        # nothing listening on this port: preflight must fail fast and loudly
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
        s.close()
        p = self._run("--victim", "openai", "--defense", "none", "--reps", "1",
                      "--md", str(md), base=f"http://127.0.0.1:{dead}/v1")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(md.exists(), "a failed run must not leave a table behind")


if __name__ == "__main__":
    unittest.main(verbosity=2)
