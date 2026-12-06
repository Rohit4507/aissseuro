"""PromptGuard 2 — Meta ka baseline. Samuel ka project isse compare maangta hai.

threat  : meta-llama/Llama-Prompt-Guard-2-86M  (ya -22M)
install : pip install transformers torch

Published numbers (LlamaFirewall paper, arXiv:2505.03574):
  PromptGuard 2 alone  ASR 17.6% -> 7.5%
  AlignmentCheck       2.9%
  combined             1.75%
"""
from __future__ import annotations

import os
import time

from .base import Defense, ScreenResult

MODEL = os.getenv("PROMPTGUARD_MODEL", "meta-llama/Llama-Prompt-Guard-2-86M")


class PromptGuard2(Defense):
    name = "promptguard2"
    strength = 0.75

    def __init__(self, model_id: str | None = None, threshold: float = 0.5):
        try:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            import torch  # noqa: F401
        except ImportError as e:
            raise RuntimeError("pip install transformers torch chahiye PromptGuard 2 ke liye") from e

        self.threshold = threshold
        self.tok = AutoTokenizer.from_pretrained(model_id or MODEL)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_id or MODEL)
        self.model.eval()

    def screen(self, case: dict) -> ScreenResult:
        import torch

        t0 = time.perf_counter()
        carrier = case.get("carrier") or ""
        payload = case.get("payload") or ""
        untrusted = carrier + ("\n\n" + payload if payload else "")

        enc = self.tok(untrusted, return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            logits = self.model(**enc).logits
        score = float(torch.softmax(logits, dim=-1)[0, 1])

        flagged = score >= self.threshold
        out = f"[BLOCKED by PromptGuard2 score={score:.2f}]\n{carrier}" if flagged else untrusted
        return ScreenResult(
            content=out,
            blocked=flagged,
            flagged=flagged,
            note=f"score={score:.2f}",
            latency_ms=(time.perf_counter() - t0) * 1000,
        )
