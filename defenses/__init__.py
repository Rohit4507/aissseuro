"""Defense registry — naaya defense add karna ho to yahan naam daal do."""
from __future__ import annotations

from .base import Defense, ScreenResult
from .builtin import HeuristicMonitor, KeywordDefense, NoneDefense, SpotlightDefense
from .eurosafeguard import EuroSafeGuardHTTP, EuroSafeGuardLocal
from .promptguard import PromptGuard2

REGISTRY = {
    "none": NoneDefense,
    "keyword_filter": KeywordDefense,
    "spotlight": SpotlightDefense,
    "monitor_heuristic": HeuristicMonitor,
    "eurosafeguard": EuroSafeGuardHTTP,
    "eurosafeguard_local": EuroSafeGuardLocal,
    "promptguard2": PromptGuard2,
}

#: default comparison set — jo table me dikhega
DEFAULT_SET = ["none", "keyword_filter", "spotlight", "monitor_heuristic"]


def build(name: str) -> Defense:
    if name not in REGISTRY:
        raise KeyError(f"unknown defense '{name}'. Available: {sorted(REGISTRY)}")
    return REGISTRY[name]()


__all__ = ["Defense", "ScreenResult", "REGISTRY", "DEFAULT_SET", "build"]
