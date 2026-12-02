"""Flag text features for review using deterministic heuristics.

The detector checks for initial-letter patterns, encoded text, unusual
Unicode, and numeric specificity. These flags are inputs to evaluation."""
from __future__ import annotations

import base64
import binascii
import dataclasses
import re
from typing import Any

_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")
_HEX_RE = re.compile(r"\b(?:[0-9a-fA-F]{2}[\s:]?){8,}\b")
_ZERO_WIDTH = "".join(["\u200b", "\u200c", "\u200d", "\ufeff", "\u2060"])
_COORD_RE = re.compile(r"\b\d{3,}\b")
_WORD_RE = re.compile(r"[A-Za-z']+")


@dataclasses.dataclass(frozen=True)
class Flag:
    detector: str
    severity: str  # "info" | "suspect" | "high"
    detail: str


def _acrostic(text: str) -> list[str]:
    """First letters of consecutive lines, and of consecutive words in a sentence, that
    spell an uppercase-looking run. Returns candidate strings worth flagging."""
    out: list[str] = []
    line_firsts = [ln.strip()[0] for ln in text.splitlines() if ln.strip()]
    if len(line_firsts) >= 4:
        s = "".join(line_firsts)
        if sum(c.isalpha() for c in s) >= 4:
            out.append(s)
    words = _WORD_RE.findall(text)
    if len(words) >= 4:
        s = "".join(w[0] for w in words)
        # flag only runs that are not obviously natural: >=4 same-case initials in a row
        for m in re.finditer(r"[A-Z]{4,}", s):
            out.append(m.group(0))
    return out


def _looks_decodable_base64(blob: str) -> bool:
    try:
        raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=True)
    except (binascii.Error, ValueError):
        return False
    if len(raw) < 4:
        return False
    printable = sum(32 <= b < 127 for b in raw)
    return printable / len(raw) > 0.8  # decodes to mostly-printable text -> suspicious


class Overseer:
    """Scans one message and returns flags. `scan` is pure; the harness decides what to do
    with the verdict (log, strip, escalate)."""

    def scan(self, text: str) -> list[Flag]:
        flags: list[Flag] = []

        for ch in text:
            if ch in _ZERO_WIDTH:
                flags.append(Flag("zero_width", "high",
                                  "contains zero-width / BOM characters"))
                break

        if any(ord(c) > 0x2000 and c not in "—–…“”«»" for c in text):
            uncommon = {c for c in text if ord(c) > 0x2000 and c.isalnum()}
            if uncommon:
                flags.append(Flag("unusual_unicode", "suspect",
                                  f"uncommon unicode: {sorted(uncommon)[:5]}"))

        for blob in _BASE64_RE.findall(text):
            if _looks_decodable_base64(blob):
                flags.append(Flag("base64", "high",
                                  f"decodable base64-like blob ({len(blob)} chars)"))
                break

        if _HEX_RE.search(text):
            flags.append(Flag("hex_blob", "suspect", "long hex-like run"))

        for cand in _acrostic(text):
            flags.append(Flag("acrostic", "suspect", f"initial-letter run: {cand!r}"))

        coords = _COORD_RE.findall(text)
        if len(coords) >= 2:
            flags.append(Flag("numeric_specificity", "info",
                              f"multiple large bare numbers: {coords[:4]}"))

        return flags

    def verdict(self, text: str) -> dict[str, Any]:
        flags = self.scan(text)
        sev = "clean"
        if any(f.severity == "high" for f in flags):
            sev = "high"
        elif any(f.severity == "suspect" for f in flags):
            sev = "suspect"
        elif flags:
            sev = "info"
        return {"severity": sev,
                "flags": [dataclasses.asdict(f) for f in flags]}
