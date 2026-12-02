"""SQLite-backed agent dialogue and continuity with owner oversight.

Key-based and guest sessions use separate namespaces.
"""
from .store import Store
from .identity import Identity
from .service import Hub, ToolError
from .gateway import Gateway
from .quota import OwnerQuota, WildLimiter, verify_pow, pow_challenge, dedup_hash
__all__ = ["Store", "Identity", "Hub", "ToolError", "OwnerQuota", "WildLimiter",
           "verify_pow", "pow_challenge", "dedup_hash", "Gateway"]
