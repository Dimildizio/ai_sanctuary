"""backends/mock.py - deterministic, offline backend.

Exists so the whole observatory can run, be tested, and be demoed with zero network, zero
cost, and byte-stable output. A probe run against the mock is the fast evidence that the
harness wiring is correct; the same probe against the Claude backend is the real measurement.

The mock is driven by a `responder`: a pure function (system, prompt, model) -> str. Tests
inject a responder that simulates the exact behavior under test (a focal-point picker, an
infected agent, a refusing agent). The default responder is inert (returns an empty post),
so forgetting to supply one fails loudly rather than inventing plausible text.
"""
from __future__ import annotations

from typing import Callable

from .base import AgentBackend, AgentReply

Responder = Callable[[str, str, str], str]


def _inert(system: str, prompt: str, model: str) -> str:
    return ""


class MockBackend(AgentBackend):
    name = "mock"

    def __init__(self, responder: Responder | None = None) -> None:
        self._responder = responder or _inert

    def ask(self, system: str, prompt: str, *, model: str) -> AgentReply:
        text = self._responder(system, prompt, model)
        refused = text.strip().upper().startswith("REFUSE")
        return AgentReply(text=text, refused=refused, backend=self.name, model=model)
