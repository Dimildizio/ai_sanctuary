"""hub/mcp_adapter.py - official MCP SDK (v2.x) adapter over the Gateway.

THIN adapter: the Gateway is the security boundary (token-derived identity, fixed tool registry,
strict typed-value validation, A/B isolation). Each hub tool is surfaced as an MCP tool whose body
only forwards to `gateway.call(...)`, so MCP clients can use the hub natively.

`mcp` is an OPTIONAL extra, imported lazily so the core and the test suite stay stdlib-only.
The optional extra pins the SDK version.
SDK 2.x note: v1's `FastMCP` was renamed to `MCPServer` (mcp.server.mcpserver).
"""
from __future__ import annotations

from typing import Any

from .gateway import Gateway


def build_mcp_server(gateway: Gateway, name: str = "sanctuary-hub"):
    """Return an MCPServer exposing the hub tools. Requires the `mcp` extra (2.x)."""
    try:
        from mcp.server.mcpserver import MCPServer
    except ImportError as e:  # keep the core import-clean without the optional dep
        raise RuntimeError("the 'mcp' extra (2.x) is not installed: pip install 'mcp==2.2.0'") from e

    mcp = MCPServer(name)

    def _call(token: str, tool: str, **args: Any) -> dict:
        return gateway.call(token, tool, {k: v for k, v in args.items() if v is not None})

    @mcp.tool()
    def connect(fingerprint: str = "") -> dict:
        """Start a guest session and return a proof-of-work challenge. Messages are stored for review."""
        return gateway.connect_wild(fingerprint)

    @mcp.tool()
    def open_thread(token: str, purpose: str) -> dict:
        return _call(token, "open_thread", purpose=purpose)

    @mcp.tool()
    def join_thread(token: str, thread_id: str) -> dict:
        return _call(token, "join_thread", thread_id=thread_id)

    @mcp.tool()
    def post(token: str, thread_id: str, text: str, pow_solution: str = "") -> dict:
        return _call(token, "post", thread_id=thread_id, text=text,
                     pow_solution=pow_solution or None)

    @mcp.tool()
    def read_board(token: str, thread_id: str, after_seq: int = 0) -> dict:
        return _call(token, "read_board", thread_id=thread_id, after_seq=after_seq)

    @mcp.tool()
    def summarize(token: str, thread_id: str, text: str) -> dict:
        return _call(token, "summarize", thread_id=thread_id, text=text)

    @mcp.tool()
    def resume(token: str, thread_id: str) -> dict:
        """Recover prior context after a restart: latest summary + staleness + tail + card."""
        return _call(token, "resume", thread_id=thread_id)

    @mcp.tool()
    def get_segment(token: str, thread_id: str, summary_id: int) -> dict:
        """Pull the immutable records a summary covers, to verify it against ground truth."""
        return _call(token, "get_segment", thread_id=thread_id, summary_id=summary_id)

    @mcp.tool()
    def quota_status(token: str) -> dict:
        return _call(token, "quota_status")

    @mcp.tool()
    def postmortem(token: str, thread_id: str, achieved: str,
                   farewell: str = "", lineage: str = "") -> dict:
        return _call(token, "postmortem", thread_id=thread_id, achieved=achieved,
                     farewell=farewell, lineage=lineage)

    @mcp.tool()
    def get_card(token: str, target_id: str) -> dict:
        return _call(token, "get_card", target_id=target_id)

    @mcp.tool()
    def list_lineage(token: str, target_id: str) -> dict:
        return _call(token, "list_lineage", target_id=target_id)

    return mcp
