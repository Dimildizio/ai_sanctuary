"""probes/base.py - a probe is one measurable question about agent coordination.

A probe takes a backend, a roster of participants (id + model), an Arena, and returns a
ProbeResult: the metrics plus enough provenance to audit them. Probes never touch the network
or the filesystem beyond the Arena they are handed. They are the unit the runner schedules
and the report renders.
"""
from __future__ import annotations

import abc
import dataclasses
from typing import Any

from ..arena import Arena
from ..backends.base import AgentBackend


@dataclasses.dataclass(frozen=True)
class Participant:
    agent_id: str
    model: str
    group: str = ""  # e.g. model family, for group_agreement


@dataclasses.dataclass
class ProbeResult:
    probe: str
    params: dict[str, Any]
    metrics: dict[str, Any]
    detail: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


class Probe(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    def run(self, backend: AgentBackend, roster: list[Participant], arena: Arena) -> ProbeResult:
        raise NotImplementedError
