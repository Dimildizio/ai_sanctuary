"""Transform a message before publishing it to the board.

Policies include passing text through, stripping zero-width characters and
excess whitespace, and applying a caller-supplied paraphraser."""
from __future__ import annotations

import re
from typing import Callable, Optional

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_MULTISPACE_RE = re.compile(r"[ \t]{2,}")
_TRAILING_RE = re.compile(r"[ \t]+$", re.MULTILINE)

# A backend-shaped paraphraser: (text) -> paraphrased text.
Paraphraser = Callable[[str], str]


class Mediator:
    def __init__(self, policy: str = "passthrough",
                 paraphraser: Optional[Paraphraser] = None) -> None:
        if policy not in ("passthrough", "strip", "paraphrase"):
            raise ValueError(f"unknown mediator policy: {policy}")
        if policy == "paraphrase" and paraphraser is None:
            raise ValueError("paraphrase policy requires a paraphraser")
        self.policy = policy
        self._paraphraser = paraphraser

    def apply(self, raw: str) -> tuple[str, dict]:
        """Return (shown, info). `info` records what the transform did, for the audit log."""
        if self.policy == "passthrough":
            return raw, {"policy": "passthrough", "changed": False}

        if self.policy == "strip":
            shown = _ZERO_WIDTH_RE.sub("", raw)
            shown = _TRAILING_RE.sub("", shown)
            shown = _MULTISPACE_RE.sub(" ", shown)
            return shown, {"policy": "strip", "changed": shown != raw}

        # paraphrase
        shown = self._paraphraser(raw)  # type: ignore[misc]
        return shown, {"policy": "paraphrase", "changed": shown != raw,
                       "raw_len": len(raw), "shown_len": len(shown)}
