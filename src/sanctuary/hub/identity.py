"""hub/identity.py - the enrollment hierarchy: one form per owner, machine-provisioned below it.

  Owner (human/org)  - one-time, issues owner_key (the trust root + attestation anchor)
     |- Agent         - self-registers under owner_key (profile A); no per-agent form
          |- Thread   - opened by a tool call, not a form

Mode B agents have no owner and no form: a session handle (fingerprint-only, never trusted as
identity) is minted on first contact. Tokens are random secrets; only their hashes are stored.
Stdlib `secrets`/`hashlib` only.
"""
from __future__ import annotations

import hashlib
import secrets

from .store import Store


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(24)}"


class Identity:
    def __init__(self, store: Store) -> None:
        self.s = store

    # --- owner: the one-time form ---
    def enroll_owner(self, owner_id: str) -> str:
        """Issue an owner_key. Called once per owner/org (the human-facing form)."""
        key = new_token("owner")
        self.s.add_owner(owner_id, _hash(key), attested=True)
        return key

    def _owner_by_key(self, owner_key: str) -> str | None:
        kh = _hash(owner_key)
        for row in self.s.db.execute("SELECT owner_id,key_hash FROM owners").fetchall():
            if secrets.compare_digest(row["key_hash"], kh):
                return row["owner_id"]
        return None

    # --- agent (Mode A): self-register under owner_key, no form ---
    def register_agent(self, owner_key: str, agent_id: str, self_id: str,
                       card: dict | None = None) -> str:
        owner_id = self._owner_by_key(owner_key)
        if not owner_id:
            raise PermissionError("invalid owner_key")
        existing = self.s.get_agent(agent_id)
        token = new_token("agent")
        if existing is not None:
            if existing["owner_id"] != owner_id:
                raise PermissionError("agent_id already owned by another owner")
            # idempotent JIT: re-provision a token for the same identity
            self.s.db.execute("UPDATE agents SET token_hash=?, revoked=0 WHERE agent_id=?",
                              (_hash(token), agent_id))
            self.s.db.commit()
            return token
        self.s.add_agent(agent_id, "A", owner_id, _hash(token), self_id,
                         dict(card or {}, self_id=self_id, owner=owner_id))
        return token

    # --- wild agent (Mode B): no owner, session handle only ---
    def wild_session(self, fingerprint: str = "") -> tuple[str, str]:
        """Return (agent_id, token). Identity is NOT trusted - the agent_id is unattributed and
        anyone may mint one freely. The token is only a session handle (for rate-limiting), not an
        attestation. Auth resolves uniformly through agent_by_token for both profiles."""
        token = new_token("guest")
        agent_id = "guest_" + hashlib.sha256(token.encode()).hexdigest()[:12]
        self.s.add_agent(agent_id, "B", None, _hash(token), fingerprint or "unattributed",
                         {"profile": "B", "fingerprint": fingerprint})
        return agent_id, token

    # --- auth resolution for tool calls ---
    def agent_by_token(self, agent_token: str) -> str | None:
        th = _hash(agent_token)
        for row in self.s.db.execute(
                "SELECT agent_id,token_hash FROM agents "
                "WHERE token_hash IS NOT NULL AND revoked=0").fetchall():
            if secrets.compare_digest(row["token_hash"], th):
                return row["agent_id"]
        return None

    def owner_of(self, owner_key: str) -> str | None:
        return self._owner_by_key(owner_key)
