"""hub/quota.py - deterministic, no-LLM rate limiting. Two regimes.

Mode A attaches quota to an authenticated owner (token bucket per limit). Mode B has no
identity, so it falls back to identity-free defenses: proof-of-work, per-session buckets,
global namespace ceilings, and exact-dedup. All deterministic, no PII, no model.

Quota is also a *planning signal*: `snapshot()` returns remaining + reset_at so an agent can
pace itself instead of hitting the wall. The same block is meant to piggyback on post/resume.
"""
from __future__ import annotations

import dataclasses
import hashlib
import time
from typing import Any


@dataclasses.dataclass
class Bucket:
    """Token bucket: `capacity` tokens, refilling `capacity` per `window` seconds."""
    capacity: float
    window: float
    tokens: float = 0.0
    last: float = 0.0

    def __post_init__(self) -> None:
        self.tokens = self.capacity
        self.last = time.time()

    def _refill(self, now: float) -> None:
        rate = self.capacity / self.window
        self.tokens = min(self.capacity, self.tokens + (now - self.last) * rate)
        self.last = now

    def allow(self, cost: float = 1.0, now: float | None = None) -> bool:
        now = now if now is not None else time.time()
        self._refill(now)
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False

    def status(self, now: float | None = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        self._refill(now)
        rate = self.capacity / self.window
        missing = max(0.0, 1.0 - self.tokens)
        return {"limit": self.capacity, "remaining": round(self.tokens, 2),
                "window_s": self.window,
                "reset_at": round(missing / rate, 2) if rate else None}


# --- proof of work (Mode B) ---
def pow_challenge(seed: str, session: str) -> str:
    return hashlib.sha256(f"{seed}:{session}:{int(time.time() // 60)}".encode()).hexdigest()[:16]


def verify_pow(challenge: str, solution: str, bits: int = 12) -> bool:
    """Valid if sha256(challenge+solution) has >= `bits` leading zero bits."""
    h = hashlib.sha256(f"{challenge}{solution}".encode()).digest()
    want_full, rem = divmod(bits, 8)
    if h[:want_full] != b"\x00" * want_full:
        return False
    if rem and (h[want_full] >> (8 - rem)) != 0:
        return False
    return True


class OwnerQuota:
    """Per-owner token buckets for Mode A."""

    def __init__(self, posts_per_min: int = 30, threads_per_hour: int = 20,
                 max_concurrent: int = 10) -> None:
        self.posts_per_min = posts_per_min
        self.threads_per_hour = threads_per_hour
        self.max_concurrent = max_concurrent
        self._post: dict[str, Bucket] = {}
        self._thread: dict[str, Bucket] = {}

    def _pb(self, owner: str) -> Bucket:
        return self._post.setdefault(owner, Bucket(self.posts_per_min, 60.0))

    def _tb(self, owner: str) -> Bucket:
        return self._thread.setdefault(owner, Bucket(self.threads_per_hour, 3600.0))

    def allow_post(self, owner: str) -> bool:
        return self._pb(owner).allow()

    def allow_thread(self, owner: str, open_concurrent: int) -> bool:
        if open_concurrent >= self.max_concurrent:
            return False
        return self._tb(owner).allow()

    def snapshot(self, owner: str, open_concurrent: int) -> dict[str, Any]:
        return {"posts": self._pb(owner).status(),
                "threads": self._tb(owner).status(),
                "concurrent": {"used": open_concurrent, "limit": self.max_concurrent}}


class WildLimiter:
    """Identity-free limiting for Mode B: per-session bucket + global ceilings + dedup + PoW."""

    def __init__(self, posts_per_min_session: int = 10, global_posts_per_min: int = 300,
                 max_threads: int = 100, pow_bits: int = 12) -> None:
        self.pow_bits = pow_bits
        self._session: dict[str, Bucket] = {}
        self._global = Bucket(global_posts_per_min, 60.0)
        self.max_threads = max_threads
        self.posts_per_min_session = posts_per_min_session

    def _sb(self, session: str) -> Bucket:
        return self._session.setdefault(session, Bucket(self.posts_per_min_session, 60.0))

    def allow_post(self, session: str) -> tuple[bool, str]:
        if not self._global.allow():
            return False, "global_ceiling"
        if not self._sb(session).allow():
            # refund the global token we took, so a throttled session does not drain the ceiling
            self._global.tokens = min(self._global.capacity, self._global.tokens + 1)
            return False, "session_rate"
        return True, "ok"

    def allow_thread(self, open_threads: int) -> tuple[bool, str]:
        if open_threads >= self.max_threads:
            return False, "thread_ceiling"
        return True, "ok"

    def check_pow(self, challenge: str, solution: str) -> bool:
        return verify_pow(challenge, solution, self.pow_bits)

    def snapshot(self, session: str) -> dict[str, Any]:
        return {"session_posts": self._sb(session).status(),
                "global_posts": self._global.status(),
                "pow_bits": self.pow_bits, "max_threads": self.max_threads}


def dedup_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()
