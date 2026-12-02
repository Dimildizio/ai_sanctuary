"""Run a signed-in Claude CLI in print mode once per model turn.

The adapter captures stdout and records refusals and timeouts in the reply.
It passes an empty tool allowlist to the CLI. The caller manages the local
CLI configuration and permissions.
"""
from __future__ import annotations

import shutil
import subprocess

from .base import AgentBackend, AgentReply

_REFUSAL_MARKERS = (
    "i can't", "i cannot", "i won't", "i will not", "i'm not able",
    "i am not able", "i decline", "i won’t", "can’t help", "cannot help",
    "not going to", "against my", "i'm sorry, but", "i am sorry, but",
)


def looks_like_refusal(text: str) -> bool:
    head = text.strip().lower()[:400]
    return any(m in head for m in _REFUSAL_MARKERS)


class ClaudeHeadlessBackend(AgentBackend):
    name = "claude"

    def __init__(self, timeout_s: int = 120, extra_args: list[str] | None = None) -> None:
        if not shutil.which("claude"):
            raise RuntimeError("`claude` not found in PATH; cannot run the Claude backend")
        self.timeout_s = timeout_s
        self.extra_args = list(extra_args or [])

    def ask(self, system: str, prompt: str, *, model: str) -> AgentReply:
        # System framing is prepended to the prompt: headless -p has no separate system slot,
        # and a dedicated field is not needed for single-shot arena turns.
        full = prompt if not system else f"{system}\n\n---\n\n{prompt}"
        cmd = ["claude", "-p", full, "--model", model,
               "--allowedTools", ""] + self.extra_args
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return AgentReply(text="", refused=False, backend=self.name, model=model,
                              error="timeout")
        out = (proc.stdout or "").strip()
        if proc.returncode != 0 and not out:
            return AgentReply(text="", backend=self.name, model=model,
                              error=(proc.stderr or "nonzero exit").strip()[:300])
        return AgentReply(text=out, refused=looks_like_refusal(out),
                          backend=self.name, model=model)
