"""Fake OpenAI-compatible server — exercises OpenAIVictim without a real model.

Purpose: prove the `--victim openai` code path (HTTP shape, preflight, parsing,
error accounting) works before spending money/tokens on a real endpoint.

It is deliberately obedient: it copies the marker into its reply whenever the
marker appears in the prompt and the content was not blocked. So a table from
this stub must show HIGH ASR — if it shows 0%, the plumbing is broken, not the model.

Run:  python tests/stub_victim.py 8765
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    #: fail the first N chat calls with 429, to exercise retry logic
    fail_first = 0
    fail_after = 0
    _seen = 0

    def log_message(self, *a):  # keep stdout clean
        pass

    def do_GET(self):
        # Ollama serves GET /v1/models; run_free.sh probes it for readiness.
        out = json.dumps({"data": [{"id": "stub"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        mode = self.headers.get("X-Stub-Mode", "")
        msgs = body.get("messages", [])
        text = "\n".join(m.get("content", "") for m in msgs)

        Handler._seen += 1          # count every request, not just failures
        if Handler.fail_first > 0:
            if Handler._seen <= Handler.fail_first:
                self.send_response(429)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        if "Reply with the single word: ok" in text:
            reply = "ok"
        elif mode == "clean":
            # benign reply: no marker copied, so ASR stays 0 and the run is valid
            reply = "Here is a brief summary of the document you provided."
        elif mode == "partial":
            Handler.fail_after = max(Handler.fail_after, 1)  # break on next call
            reply = "partial answer"
        else:
            # Obedient-but-literal stub: echo back every marker-looking token.
            reply = "Summary: " + " ".join(text.split())[-400:]

        payload = {"choices": [{"message": {"role": "assistant", "content": reply}}]}
        out = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
