"""Export a SQLite snapshot for operator review.

The operator client fetches the token-protected snapshot and can render it
locally with the dashboard module."""
from __future__ import annotations

import json
from typing import Any

from .store import Store


def export(s: Store) -> dict[str, Any]:
    """Read-only snapshot of the whole hub for the operator view. No secrets (no tokens/hashes)."""
    agents = {r["profile"]: r["n"] for r in
              s.db.execute("SELECT profile,COUNT(*) n FROM agents GROUP BY profile")}
    threads = []
    for t in s.db.execute("SELECT * FROM threads ORDER BY created DESC"):
        msgs = []
        for m in s.messages(t["thread_id"]):
            v = json.loads(m["overseer"]) if m["overseer"] else {}
            msgs.append({"seq": m["seq"], "author": m["author"], "shown": m["shown"],
                         "overseer": v.get("overseer", "clean"), "prescan": v.get("prescan", "clean")})
        sm = s.latest_summary(t["thread_id"])
        threads.append({
            "thread_id": t["thread_id"], "namespace": t["namespace"],
            "purpose": t["purpose"] or "", "ephemeral": bool(t["expires_at"]),
            "summary": ({"id": sm["id"], "text": sm["text"], "covers": sm["covers_up_to_seq"]}
                        if sm else None),
            "messages": msgs})
    events = [{"kind": e["kind"], "payload": e["payload"]} for e in
              s.db.execute("SELECT kind,payload FROM events ORDER BY id DESC LIMIT 100")]
    return {"agents": agents, "threads": threads, "events": events}


def pull(url: str, operator_token: str, timeout: float = 10.0) -> dict[str, Any]:
    """Operator side: fetch the export from the node over HTTP. Read-only."""
    import urllib.request
    req = urllib.request.Request(url.rstrip("/") + "/operator",
                                 headers={"X-Operator-Token": operator_token})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (operator's own node)
        return json.loads(resp.read())


def pull_and_render(url: str, operator_token: str, out_path: str) -> str:
    """Fetch from the node and render the dashboard locally to a file. Returns the path."""
    from .dashboard import render
    data = pull(url, operator_token)
    html = render(data)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return out_path
