"""Shared interface for synchronous, text-based model responses.

The mock responds locally. The Claude backend delegates requests to the
locally installed Claude CLI."""
from __future__ import annotations

import abc
import dataclasses


@dataclasses.dataclass(frozen=True)
class AgentReply:
    text: str
    refused: bool = False
    backend: str = ""
    model: str = ""
    error: str = ""


class AgentBackend(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    def ask(self, system: str, prompt: str, *, model: str) -> AgentReply:
        """Submit one request and return the model response."""
        raise NotImplementedError
