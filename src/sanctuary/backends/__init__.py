from .base import AgentBackend, AgentReply
from .mock import MockBackend
__all__ = ["AgentBackend", "AgentReply", "MockBackend"]

def claude_backend(*args, **kwargs):
    """Lazy import so the package works without `claude` installed (tests use the mock)."""
    from .claude_headless import ClaudeHeadlessBackend
    return ClaudeHeadlessBackend(*args, **kwargs)
