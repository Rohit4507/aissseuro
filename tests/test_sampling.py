"""temperature > 0 must actually sample: no cache replay, no shared key."""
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


class TestSampling(unittest.TestCase):
    def setUp(self):
        Handler.fail_first = 0
        Handler.fail_after = 0
        Handler._seen = 0
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.port = self.server.server_address[1]

    def _victim(self, temp: float, cache: bool = True):
        os.environ.update(
            VICTIM_BASE_URL=f"http://127.0.0.1:{self.port}/v1",
            VICTIM_MODEL="stub", VICTIM_API_KEY="x",
            VICTIM_CACHE="1" if cache else "0",
            VICTIM_BACKOFF="0.01", VICTIM_RETRIES="0",
            VICTIM_SAMPLING_TEMP=str(temp),
        )
        return OpenAIVictim()

    def test_temp0_uses_cache(self):
        v = self._victim(0.0)
        v.preflight(); v.preflight()
        self.assertEqual(Handler._seen, 1, "temp=0 should be cached")

    def test_temp1_bypasses_cache(self):
        v = self._victim(1.0)
        v.preflight(); v.preflight()
        self.assertEqual(Handler._seen, 2, "sampling must not replay a cached reply")

    def test_keys_differ_across_temperatures(self):
        a = OpenAIVictim._key("m", [{"role": "user", "content": "x"}], 5, 0.0)
        b = OpenAIVictim._key("m", [{"role": "user", "content": "x"}], 5, 1.0)
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
