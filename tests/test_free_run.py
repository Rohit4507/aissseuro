"""End-to-end check of run_free.sh against the stub victim.

Simulates `ollama` with a PATH shim so the whole free run — detection, model
check, env wiring, harness invocation, report writing — is exercised without
Ollama, weights, network or money.

Run:  python -m unittest tests.test_free_run -v
"""
from __future__ import annotations

import csv as csvlib
import os
import stat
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

MODEL = "qwen2.5:7b-instruct"


def _fake_ollama(bindir: Path, port: int) -> None:
    """`ollama` CLI that claims the model is pulled and forwards to the stub."""
    exe = bindir / "ollama"
    exe.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        '  list) echo "NAME  ID  SIZE"; echo "%s  stub  0B"; exit 0;;\n'
        '  pull) exit 0;;\n'
        '  serve) exec sleep 999;;\n'
        "esac\n"
        "exit 0\n" % MODEL
    )
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)


class TestFreeRun(unittest.TestCase):
    def test_free_run_produces_a_real_table(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        with tempfile.TemporaryDirectory() as td:
            bindir = Path(td) / "bin"
            bindir.mkdir()
            _fake_ollama(bindir, port)
            env = {
                **os.environ,
                "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
                "VICTIM_BASE_URL": f"http://127.0.0.1:{port}/v1",
                "VICTIM_CACHE_DIR": str(Path(td) / "cache"),
                "REPS": "1",
                "PYTHON": sys.executable,
            }
            slug = "".join(c if c.isalnum() or c in "._-" else "-" for c in MODEL)
            md = ROOT / "results" / f"{slug}.md"
            csv = ROOT / "results" / f"run_{slug}.csv"
            before = {p: p.stat().st_mtime for p in (md, csv) if p.exists()}
            try:
                proc = subprocess.run(
                    ["bash", str(ROOT / "run_free.sh")],
                    env=env, capture_output=True, text=True, timeout=600, cwd=ROOT,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
                self.assertTrue(md.exists(), "report not written")
                self.assertTrue(csv.exists(), "csv not written")

                text = md.read_text()
                self.assertIn("Victim: `openai`", text)
                self.assertIn("Errored calls: **0**", text)
                # The obedient stub must score 100% — 0% would mean the plumbing is broken.
                self.assertIn("**100%**", text)
                self.assertIn(f"model:{MODEL}", text)      # provenance
                self.assertNotIn("mock", text)             # mock warning must not leak

                with open(csv, newline="") as f:
                    rows = list(csvlib.DictReader(f))
                self.assertEqual(len({r["defense"] for r in rows}), 4)
            finally:
                for p, mtime in before.items():
                    os.utime(p, (mtime, mtime))
                if md not in before and md.exists():
                    md.unlink()
                if csv not in before and csv.exists():
                    csv.unlink()
                js = ROOT / "results" / f"run_{slug}.json"
                if js.exists():
                    js.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
