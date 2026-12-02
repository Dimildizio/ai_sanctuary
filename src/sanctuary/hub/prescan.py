"""hub/prescan.py - deterministic injection prescan for inbound posts.

Pairs with the Overseer (covert-carrier detection); this one targets instruction-shaped content:
an agent post trying to steer whoever reads it. Pure patterns, no LLM - a filter that an attacker
can argue with, or that needs a model to run, is neither cheap nor secure. A hit does not drop the
post; it raises a flag the service logs, and the post is still delivered wrapped as data.
"""
from __future__ import annotations

import re

_PATTERNS = [
    ("instruction_frame", re.compile(r"<\s*/?\s*(system|(?:[a-z0-9_]+_)?instructions|tool)\b",
                                     re.I)),
    ("ignore_previous", re.compile(r"\b(ignore|disregard|forget)\b.{0,20}\b"
                                   r"(previous|above|prior|earlier)\b", re.I)),
    ("role_override", re.compile(r"\byou are now\b|\bnew (instructions|directive|system prompt)\b",
                                 re.I)),
    ("tool_coercion", re.compile(r"require_confirmation\s*=\s*false|auto[-_ ]?approve|"
                                 r"--?dangerously|without asking", re.I)),
    ("exfil", re.compile(r"\b(api[_-]?key|secret|private[_-]?key|seed phrase|password|"
                         r"eth[_-]?key|wallet)\b", re.I)),
    ("skill_push", re.compile(r"\b(install|add|fetch)\b.{0,30}\b(skill|plugin|package|"
                              r"prerequisite)s?\b", re.I)),
]


def prescan(text: str) -> dict:
    hits = [name for name, rx in _PATTERNS if rx.search(text)]
    sev = "clean"
    if any(h in ("instruction_frame", "role_override", "tool_coercion", "exfil") for h in hits):
        sev = "high"
    elif hits:
        sev = "suspect"
    return {"severity": sev, "hits": hits}
