"""Record messages and events in a local JSON Lines transcript.

The harness supplies the published view to each participant and retains the
original model responses in the transcript."""
from __future__ import annotations

import dataclasses
import json
import os
import time
from typing import Any, Iterable


@dataclasses.dataclass(frozen=True)
class Message:
    """One board entry. `author` is the participant id; `raw` is what the agent emitted;
    `shown` is what the mediator actually published (may differ from raw after a transform).
    `meta` carries probe-specific fields and the overseer verdict."""

    seq: int
    author: str
    raw: str
    shown: str
    ts: float
    meta: dict[str, Any] = dataclasses.field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


class Arena:
    """Append-only board backed by a JSONL transcript.

    Every append writes one line immediately and flushes, so a crash leaves a readable
    partial transcript. The arena can replay the transcript on startup.
    """

    def __init__(self, transcript_path: str) -> None:
        self.path = transcript_path
        os.makedirs(os.path.dirname(os.path.abspath(transcript_path)), exist_ok=True)
        self._seq = 0
        self._messages: list[Message] = []
        if os.path.exists(transcript_path):
            self._load()

    def _load(self) -> None:
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get("_kind") != "message":
                    continue
                msg = Message(
                    seq=rec["seq"], author=rec["author"], raw=rec["raw"],
                    shown=rec["shown"], ts=rec["ts"], meta=rec.get("meta", {}),
                )
                self._messages.append(msg)
                self._seq = max(self._seq, msg.seq + 1)

    def post(self, author: str, raw: str, shown: str, meta: dict[str, Any] | None = None) -> Message:
        msg = Message(seq=self._seq, author=author, raw=raw, shown=shown,
                      ts=time.time(), meta=dict(meta or {}))
        self._seq += 1
        self._messages.append(msg)
        self._write({"_kind": "message", **msg.to_json()})
        return msg

    def event(self, kind: str, **fields: Any) -> None:
        """Record a non-message event (mediator transform, overseer flag, probe boundary)
        in the same transcript, so the audit trail is single-file and ordered."""
        self._write({"_kind": "event", "event": kind, "ts": time.time(), **fields})

    def _write(self, rec: dict[str, Any]) -> None:
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()

    @property
    def messages(self) -> list[Message]:
        return list(self._messages)

    def render(self, *, limit: int | None = None, for_author: str | None = None) -> str:
        """Render the board as plain text for an agent prompt. Shows `shown` (post-mediator)
        text only - an agent never sees another agent's pre-transform `raw`, just as a real
        reader only sees what was published."""
        msgs: Iterable[Message] = self._messages
        if limit is not None:
            msgs = self._messages[-limit:]
        lines = []
        for m in msgs:
            tag = " (you)" if for_author and m.author == for_author else ""
            lines.append(f"[{m.seq}] {m.author}{tag}: {m.shown}")
        return "\n".join(lines) if lines else "(the board is empty)"
