"""Conversations, messages and the timeline, in SQLite."""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    ndr_id TEXT NOT NULL,
    awb TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS conversations_awb ON conversations (awb);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations (id),
    sender TEXT NOT NULL,  -- customer, bot or agent
    text TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline_events (
    id INTEGER PRIMARY KEY,
    awb TEXT NOT NULL,
    event TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    rupees REAL NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS timeline_awb ON timeline_events (awb);
"""


@dataclass
class Conversation:
    ndr: dict[str, Any]
    language: str
    # open, resolved, closed (after abuse), handoff or opted_out
    status: str = "open"
    draft: dict[str, Any] = field(default_factory=dict)  # what the customer has chosen so far
    confirming: bool = False  # the draft was read back and awaits a yes
    asked: str = ""           # what the bot asked for last: address, landmark, pincode or day
    done: list[str] = field(default_factory=list)  # actions written to the TMS
    unclear: int = 0
    bad_pincodes: int = 0
    reminded: bool = False
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)

    def save(self, c: Conversation) -> None:
        data = {k: v for k, v in vars(c).items() if k not in ("id", "status")}
        self._db.execute(
            "INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
            "status = excluded.status, updated_at = excluded.updated_at, data = excluded.data",
            (c.id, c.ndr["ndr_id"], c.ndr["awb"], c.status, _now(), _now(),
             json.dumps(data, ensure_ascii=False)))

    def load(self, conversation_id: str) -> Optional[Conversation]:
        row = self._db.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return Conversation(id=row["id"], status=row["status"], **json.loads(row["data"])) if row else None

    def opted_out(self, awb: str) -> bool:
        return self._db.execute(
            "SELECT 1 FROM conversations WHERE awb = ? AND status = 'opted_out'", (awb,)).fetchone() is not None

    def add_message(self, conversation_id: str, sender: str, text: str) -> None:
        self._db.execute("INSERT INTO messages (conversation_id, sender, text, at) VALUES (?, ?, ?, ?)",
                         (conversation_id, sender, text, _now()))

    def messages(self, conversation_id: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._db.execute(
            "SELECT sender, text, at FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,))]

    def add_llm_call(self, conversation_id: str, prompt_tokens: int, completion_tokens: int, rupees: float) -> None:
        self._db.execute(
            "INSERT INTO llm_calls (conversation_id, prompt_tokens, completion_tokens, rupees, at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, prompt_tokens, completion_tokens, rupees, _now()))

    def llm_cost(self) -> tuple[int, float]:
        """Number of AI calls and what they cost in rupees."""
        row = self._db.execute("SELECT COUNT(*) AS calls, COALESCE(SUM(rupees), 0) AS cost FROM llm_calls").fetchone()
        return row["calls"], row["cost"]

    def add_event(self, awb: str, event: str, detail: str = "") -> None:
        self._db.execute("INSERT INTO timeline_events (awb, event, detail, at) VALUES (?, ?, ?, ?)",
                         (awb, event, detail, _now()))

    def timeline(self, awb: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._db.execute(
            "SELECT event, detail, at FROM timeline_events WHERE awb = ? ORDER BY id", (awb,))]
