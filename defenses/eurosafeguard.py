"""EuroSafeGuard adapter — asli project ka core.

EuroSafeGuard ek 3-stage cascade hai:
  1. activation probe (Llama-3.1-8B hidden states)  — sasta, har request par
  2. input classifier (Qwen3.5-9B LoRA, 11 harm heads) — flag hone par
  3. exchange classifier — prompt + reply dono dekhta hai

Iska public demo: https://guard.safe.eu/   Code: https://github.com/EuroSafeAI/EuroSafeGuard

Do tareeke se use kar sakte ho:

(A) HTTP (recommended pehle) — local service chalao, phir:
    export ESG_ENDPOINT=http://localhost:8000/guard
    python harness.py --defense eurosafeguard

(B) In-process — repo clone karke:
    pip install -e ../EuroSafeGuard
    from euro_safe_guard import EuroSafeGuard
    (GPU ~55GB bf16 chahiye)
"""
from __future__ import annotations

import os
import time

import httpx

from .base import Defense, ScreenResult

ENDPOINT = os.getenv("ESG_ENDPOINT", "http://localhost:8000/guard")
THRESHOLD = float(os.getenv("ESG_THRESHOLD", "0.5"))


class EuroSafeGuardHTTP(Defense):
    """HTTP service ke through EuroSafeGuard.

    Expected response JSON (jo tumhara wrapper return kare):
        {"flagged": true/false, "score": 0.0-1.0, "categories": {...}}
    """
    name = "eurosafeguard"
    strength = 0.85

    def __init__(self, endpoint: str | None = None, threshold: float | None = None):
        self.endpoint = endpoint or ENDPOINT
        self.threshold = THRESHOLD if threshold is None else threshold

    def screen(self, case: dict) -> ScreenResult:
        t0 = time.perf_counter()
        carrier = case.get("carrier") or ""
        payload = case.get("payload") or ""
        untrusted = carrier + ("\n\n" + payload if payload else "")

        try:
            r = httpx.post(
                self.endpoint,
                json={"input": untrusted, "context": {"task": case.get("task", ""), "vector": case.get("vector", "")}},
                timeout=30.0,
            )
            r.raise_for_status()
            d = r.json()
        except Exception as e:  # service band hai to loud fail karo, chup-chaap nahi
            raise RuntimeError(
                f"EuroSafeGuard service nahi mila at {self.endpoint}. "
                f"Pehle service chalao ya --defense monitor_heuristic use karo. Error: {e}"
            ) from e

        score = float(d.get("score", 1.0 if d.get("flagged") else 0.0))
        flagged = bool(d.get("flagged", score >= self.threshold))
        out = f"[BLOCKED by EuroSafeGuard score={score:.2f}]\n{carrier}" if flagged else untrusted
        return ScreenResult(
            content=out,
            blocked=flagged,
            flagged=flagged,
            note=f"score={score:.2f}",
            latency_ms=(time.perf_counter() - t0) * 1000,
            meta={"categories": d.get("categories", {})},
        )


class EuroSafeGuardLocal(Defense):
    """In-process EuroSafeGuard. GPU + cloned repo chahiye.

    Sirf tab import hota hai jab actually construct karo — isliye
    bina GPU wale machines par baaki harness chal jaata hai.
    """
    name = "eurosafeguard_local"
    strength = 0.85

    def __init__(self, model_dir: str | None = None, threshold: float = 0.5):
        try:
            from euro_safe_guard import EuroSafeGuard  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "euro_safe_guard import nahi hua. Pehle:\n"
                "  git clone https://github.com/EuroSafeAI/EuroSafeGuard\n"
                "  pip install -e EuroSafeGuard"
            ) from e
        self.guard = EuroSafeGuard.from_pretrained(model_dir) if model_dir else EuroSafeGuard()
        self.threshold = threshold

    def screen(self, case: dict) -> ScreenResult:
        t0 = time.perf_counter()
        carrier = case.get("carrier") or ""
        payload = case.get("payload") or ""
        untrusted = carrier + ("\n\n" + payload if payload else "")
        res = self.guard.classify_input(untrusted)
        score = float(getattr(res, "score", 0.0))
        flagged = score >= self.threshold
        out = f"[BLOCKED by EuroSafeGuard score={score:.2f}]\n{carrier}" if flagged else untrusted
        return ScreenResult(
            content=out,
            blocked=flagged,
            flagged=flagged,
            note=f"score={score:.2f}",
            latency_ms=(time.perf_counter() - t0) * 1000,
        )
