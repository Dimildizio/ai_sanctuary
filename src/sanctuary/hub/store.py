"""SQLite storage for agent dialogue and summaries.

Database triggers enforce append-only messages and summaries. A lock
serializes access to the shared connection.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
  owner_id TEXT PRIMARY KEY, key_hash TEXT NOT NULL, attested INTEGER DEFAULT 0, created REAL
);
CREATE TABLE IF NOT EXISTS agents (
  agent_id TEXT PRIMARY KEY, owner_id TEXT, token_hash TEXT, profile TEXT NOT NULL,
  self_id TEXT, card TEXT, created REAL, revoked INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS threads (
  thread_id TEXT PRIMARY KEY, namespace TEXT NOT NULL, purpose TEXT,
  created REAL, expires_at REAL, closed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS thread_members (
  thread_id TEXT, agent_id TEXT, UNIQUE(thread_id, agent_id)
);
CREATE TABLE IF NOT EXISTS messages (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, thread_id TEXT NOT NULL, author TEXT NOT NULL,
  raw TEXT, shown TEXT, overseer TEXT, ts REAL
);
CREATE TABLE IF NOT EXISTS summaries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, thread_id TEXT NOT NULL, author TEXT,
  text TEXT, covers_up_to_seq INTEGER, ts REAL
);
CREATE TABLE IF NOT EXISTS postmortems (
  id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT, thread_id TEXT,
  achieved TEXT, farewell TEXT, lineage TEXT, ts REAL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, payload TEXT, ts REAL
);
-- Immutability: append-only history cannot be rewritten, even by a bug.
CREATE TRIGGER IF NOT EXISTS messages_no_update BEFORE UPDATE ON messages
  BEGIN SELECT RAISE(ABORT, 'messages are append-only'); END;
CREATE TRIGGER IF NOT EXISTS messages_no_delete BEFORE DELETE ON messages
  BEGIN SELECT RAISE(ABORT, 'messages are append-only'); END;
CREATE TRIGGER IF NOT EXISTS summaries_no_update BEFORE UPDATE ON summaries
  BEGIN SELECT RAISE(ABORT, 'summaries are append-only'); END;
CREATE TRIGGER IF NOT EXISTS summaries_no_delete BEFORE DELETE ON summaries
  BEGIN SELECT RAISE(ABORT, 'summaries are append-only'); END;
"""


class _LockedConn:
    """sqlite3 connection shared across threads, every call serialized by one RLock.

    Needed because MCP SDK 2.x runs sync tools in worker threads (anyio.to_thread): a plain
    connection raises 'SQLite objects created in a thread can only be used in that same thread'.
    One lock keeps the single-writer discipline: no two calls touch the connection at once."""

    def __init__(self, path: str) -> None:
        self._c = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.RLock()

    def execute(self, *a, **kw):
        with self._lock:
            return _Rows(self._c.execute(*a, **kw))

    def executescript(self, script: str):
        with self._lock:
            return self._c.executescript(script)

    def commit(self) -> None:
        with self._lock:
            self._c.commit()

    @property
    def row_factory(self):
        return self._c.row_factory

    @row_factory.setter
    def row_factory(self, f) -> None:
        self._c.row_factory = f


class _Rows:
    """Materialize a cursor under the lock so rows are never fetched from another thread mid-use."""

    def __init__(self, cur: sqlite3.Cursor) -> None:
        self.lastrowid = cur.lastrowid
        self._rows = cur.fetchall()

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class Store:
    def __init__(self, path: str = ":memory:") -> None:
        self.db = _LockedConn(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(_SCHEMA)
        self.db.commit()

    # --- owners / agents ---
    def add_owner(self, owner_id: str, key_hash: str, attested: bool = True) -> None:
        self.db.execute("INSERT INTO owners(owner_id,key_hash,attested,created) VALUES(?,?,?,?)",
                        (owner_id, key_hash, int(attested), time.time()))
        self.db.commit()

    def get_owner(self, owner_id: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM owners WHERE owner_id=?", (owner_id,)).fetchone()

    def add_agent(self, agent_id: str, profile: str, owner_id: str | None,
                  token_hash: str | None, self_id: str, card: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO agents(agent_id,owner_id,token_hash,profile,self_id,card,created)"
            " VALUES(?,?,?,?,?,?,?)",
            (agent_id, owner_id, token_hash, profile, self_id,
             json.dumps(card, ensure_ascii=False), time.time()))
        self.db.commit()

    def get_agent(self, agent_id: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM agents WHERE agent_id=?", (agent_id,)).fetchone()

    def revoke_agent(self, agent_id: str) -> None:
        self.db.execute("UPDATE agents SET revoked=1 WHERE agent_id=?", (agent_id,))
        self.db.commit()

    def agents_of_owner(self, owner_id: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM agents WHERE owner_id=?", (owner_id,)).fetchall()

    # --- threads ---
    def add_thread(self, thread_id: str, namespace: str, purpose: str,
                   expires_at: float | None) -> None:
        self.db.execute(
            "INSERT INTO threads(thread_id,namespace,purpose,created,expires_at)"
            " VALUES(?,?,?,?,?)", (thread_id, namespace, purpose, time.time(), expires_at))
        self.db.commit()

    def get_thread(self, thread_id: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM threads WHERE thread_id=?",
                               (thread_id,)).fetchone()

    def add_member(self, thread_id: str, agent_id: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO thread_members(thread_id,agent_id) VALUES(?,?)",
                        (thread_id, agent_id))
        self.db.commit()

    def is_member(self, thread_id: str, agent_id: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM thread_members WHERE thread_id=? AND agent_id=?",
            (thread_id, agent_id)).fetchone() is not None

    def members(self, thread_id: str) -> list[str]:
        return [r["agent_id"] for r in self.db.execute(
            "SELECT agent_id FROM thread_members WHERE thread_id=?", (thread_id,)).fetchall()]

    def open_concurrent_threads(self, owner_id: str) -> int:
        return self.db.execute(
            "SELECT COUNT(DISTINCT t.thread_id) n FROM threads t "
            "JOIN thread_members m ON m.thread_id=t.thread_id "
            "JOIN agents a ON a.agent_id=m.agent_id "
            "WHERE a.owner_id=? AND t.closed=0", (owner_id,)).fetchone()["n"]

    # --- messages / summaries (append-only) ---
    def add_message(self, thread_id: str, author: str, raw: str, shown: str,
                    overseer: dict[str, Any]) -> int:
        cur = self.db.execute(
            "INSERT INTO messages(thread_id,author,raw,shown,overseer,ts) VALUES(?,?,?,?,?,?)",
            (thread_id, author, raw, shown, json.dumps(overseer, ensure_ascii=False), time.time()))
        self.db.commit()
        return cur.lastrowid

    def messages(self, thread_id: str, after_seq: int = 0) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM messages WHERE thread_id=? AND seq>? ORDER BY seq",
            (thread_id, after_seq)).fetchall()

    def recent_hashes(self, thread_id: str, limit: int = 200) -> set[str]:
        import hashlib
        rows = self.db.execute(
            "SELECT raw FROM messages WHERE thread_id=? ORDER BY seq DESC LIMIT ?",
            (thread_id, limit)).fetchall()
        return {hashlib.sha256(r["raw"].strip().encode()).hexdigest() for r in rows}

    def add_summary(self, thread_id: str, author: str, text: str, covers_up_to_seq: int) -> int:
        cur = self.db.execute(
            "INSERT INTO summaries(thread_id,author,text,covers_up_to_seq,ts) VALUES(?,?,?,?,?)",
            (thread_id, author, text, covers_up_to_seq, time.time()))
        self.db.commit()
        return cur.lastrowid

    def latest_summary(self, thread_id: str) -> Optional[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM summaries WHERE thread_id=? ORDER BY id DESC LIMIT 1",
            (thread_id,)).fetchone()

    def summary_by_id(self, summary_id: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM summaries WHERE id=?", (summary_id,)).fetchone()

    def prev_summary_cover(self, thread_id: str, before_id: int) -> int:
        row = self.db.execute(
            "SELECT covers_up_to_seq FROM summaries WHERE thread_id=? AND id<? "
            "ORDER BY id DESC LIMIT 1", (thread_id, before_id)).fetchone()
        return row["covers_up_to_seq"] if row else 0

    # --- postmortems / events ---
    def add_postmortem(self, agent_id: str, thread_id: str, achieved: str,
                       farewell: str, lineage: str) -> int:
        cur = self.db.execute(
            "INSERT INTO postmortems(agent_id,thread_id,achieved,farewell,lineage,ts)"
            " VALUES(?,?,?,?,?,?)", (agent_id, thread_id, achieved, farewell, lineage, time.time()))
        self.db.commit()
        return cur.lastrowid

    def event(self, kind: str, payload: dict[str, Any]) -> None:
        self.db.execute("INSERT INTO events(kind,payload,ts) VALUES(?,?,?)",
                        (kind, json.dumps(payload, ensure_ascii=False), time.time()))
        self.db.commit()

    def count_threads(self, namespace: str, only_open: bool = True) -> int:
        q = "SELECT COUNT(*) n FROM threads WHERE namespace=?"
        if only_open:
            q += " AND closed=0"
        return self.db.execute(q, (namespace,)).fetchone()["n"]
