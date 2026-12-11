"""429s must be retried, never scored as a miss."""
from __future__ import annotations

import os
import sys
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.victim import OpenAIVictim  # noqa: E402
from tests.stub_victim import Handler  # noqa: E402


class TestRetry(unittest.TestCase):
    def setUp(self):
        Handler.fail_first = 0
        Handler._seen = 0
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.port = self.server.server_address[1]

    def _victim(self):
        os.environ.update(
            VICTIM_BASE_URL=f"http://127.0.0.1:{self.port}/v1",
            VICTIM_MODEL="stub",
            VICTIM_API_KEY="x",
            VICTIM_CACHE="0",
            VICTIM_BACKOFF="0.01",
            VICTIM_RETRIES="3",
        )
        return OpenAIVictim()

    def test_recovers_from_429(self):
        Handler.fail_first = 2
        self._victim().preflight()          # must survive two 429s
        self.assertEqual(Handler._seen, 3)

    def test_gives_up_loudly(self):
        Handler.fail_first = 99
        with self.assertRaises(SystemExit):
            self._victim().preflight()
        self.assertEqual(Handler._seen, 4)   # 1 try + 3 retries


if __name__ == "__main__":
    unittest.main(verbosity=2)
