"""Defense plugin interface.

Koi bhi defense add karni ho to: subclass Defense, implement screen(), 
phir defenses/__init__.py ke REGISTRY me naam register kar do. Bas.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ScreenResult:
    content: str                 # jo content agent ko dikhega
    blocked: bool = False        # defense ne poora content reject kar diya
    flagged: bool = False        # monitor ne injection flag kiya (block nahi kiya)
    latency_ms: float = 0.0
    note: str = ""
    meta: dict = field(default_factory=dict)


class Defense:
    """Har defense ka base class."""
    name: str = "base"
    #: ye defense kitna content transform karta hai (0 = kuch nahi, 1 = sab redact)
    strength: float = 0.0

    def screen(self, case: dict) -> ScreenResult:  # pragma: no cover - abstract
        raise NotImplementedError

    def __repr__(self) -> str:
        return f"<Defense {self.name}>"
