"""Conversations, messages and the timeline, in SQLite."""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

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
CREATE INDEX IF NOT EXISTS conversations_ndr ON conversations (ndr_id);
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
CREATE INDEX IF NOT EXISTS messages_conversation ON messages (conversation_id);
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
    unserved: str = ""  # a real pincode the TMS does not deliver to
    reminded: bool = False
    source: str = "feed"  # feed, demo or eval
    agent: str = ""       # who at the desk has taken over; the bot stays silent meanwhile
    booked: dict[str, str] = field(default_factory=dict)  # the slot last saved in the TMS
    link_resent: bool = False
    resolved_at: str = "" # first change saved in the TMS
    account: str = ""     # which TMS account, for eval; "" is our own
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    # Two TMS accounts can hand out the same ids, so our records add the account.
    @property
    def ndr_key(self) -> str:
        return f"{self.account}:{self.ndr['ndr_id']}" if self.account else self.ndr["ndr_id"]

    @property
    def awb_key(self) -> str:
        return f"{self.account}:{self.ndr['awb']}" if self.account else self.ndr["awb"]

    @property
    def waiting(self) -> bool:
        """The customer still has to answer. After an address or payment change, that is the day."""
        return not self.agent and (self.status == "open" or (
            self.status == "resolved" and self.asked == "day" and not {"reattempt", "rto"} & set(self.done)))

    @property
    def outcome(self) -> str:
        """The change that decides what happens to the parcel now: a later one replaces an earlier one."""
        moves = [a for a in self.done if a in ("reattempt", "rto")]
        return moves[-1] if moves else self.done[-1] if self.done else ""


class Store:
    def __init__(self, path: str, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self._clock = clock
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(SCHEMA)

    def _now(self, ago: timedelta = timedelta()) -> str:
        return (self._clock() - ago).astimezone(timezone.utc).isoformat(timespec="milliseconds")

    def save(self, c: Conversation) -> None:
        data = {k: v for k, v in vars(c).items() if k not in ("id", "status")}
        self._db.execute(
            "INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
            "status = excluded.status, updated_at = excluded.updated_at, data = excluded.data",
            (c.id, c.ndr_key, c.awb_key, c.status, self._now(), self._now(),
             json.dumps(data, ensure_ascii=False)))

    def load(self, conversation_id: str) -> Optional[Conversation]:
        row = self._db.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return Conversation(id=row["id"], status=row["status"], **json.loads(row["data"])) if row else None

    def latest_for_ndr(self, ndr_id: str) -> Optional[str]:
        """Id of the newest conversation about an NDR."""
        row = self._db.execute(
            "SELECT id FROM conversations WHERE ndr_id = ? ORDER BY rowid DESC LIMIT 1", (ndr_id,)).fetchone()
        return row["id"] if row else None

    def silent_for(self, time: timedelta) -> list[str]:
        """Ids of conversations with no activity for this long that may still need an answer."""
        return [r["id"] for r in self._db.execute(
            "SELECT id FROM conversations WHERE status IN ('open', 'resolved') AND updated_at <= ? "
            "AND (status = 'open' OR json_extract(data, '$.asked') = 'day') ORDER BY updated_at",
            (self._now(time),))]

    def opted_out(self, c: Conversation) -> bool:
        """Whether this customer said STOP, about this shipment or another one.

        The phone number counts only for NDRs from our own feed. Test NDRs all
        share a few numbers, so one tester's STOP would silence the others.
        """
        return self._db.execute(
            "SELECT 1 FROM conversations WHERE status = 'opted_out' AND (awb = ? OR (? = 'feed' "
            "AND json_extract(data, '$.source') = 'feed' AND json_extract(data, '$.ndr.customer.phone') = ?))",
            (c.awb_key, c.source, c.ndr["customer"]["phone"])).fetchone() is not None

    def add_message(self, conversation_id: str, sender: str, text: str) -> None:
        self._db.execute("INSERT INTO messages (conversation_id, sender, text, at) VALUES (?, ?, ?, ?)",
                         (conversation_id, sender, text, self._now()))

    def messages(self, conversation_id: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._db.execute(
            "SELECT id, sender, text, at FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,))]

    def add_llm_call(self, conversation_id: str, prompt_tokens: int, completion_tokens: int, rupees: float) -> None:
        self._db.execute(
            "INSERT INTO llm_calls (conversation_id, prompt_tokens, completion_tokens, rupees, at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, prompt_tokens, completion_tokens, rupees, self._now()))

    def llm_calls_today(self) -> int:
        return self._db.execute(
            "SELECT COUNT(*) FROM llm_calls WHERE at > ?", (self._now(timedelta(days=1)),)).fetchone()[0]

    def llm_cost(self) -> tuple[int, float]:
        """Number of AI calls and what they cost in rupees."""
        row = self._db.execute("SELECT COUNT(*) AS calls, COALESCE(SUM(rupees), 0) AS cost FROM llm_calls").fetchone()
        return row["calls"], row["cost"]

    def data_since(self) -> Optional[str]:
        """When the oldest conversation started. It must not jump forward after a deploy."""
        return self._db.execute("SELECT MIN(created_at) FROM conversations").fetchone()[0]

    def now(self) -> str:
        return self._now()

    # --- the ops console ---

    def rows(self) -> list[dict[str, Any]]:
        """Every conversation with its last message, newest activity first."""
        found = []
        for r in self._db.execute(
                "SELECT c.*, m.text AS last_text, m.sender AS last_sender, "
                "(SELECT COUNT(*) FROM messages WHERE conversation_id = c.id AND sender = 'customer') AS replies "
                "FROM conversations c LEFT JOIN messages m ON m.id = "
                "(SELECT MAX(id) FROM messages WHERE conversation_id = c.id) ORDER BY c.updated_at DESC"):
            found.append({
                "conversation": Conversation(id=r["id"], status=r["status"], **json.loads(r["data"])),
                "created_at": r["created_at"], "updated_at": r["updated_at"], "replies": r["replies"],
                "last_text": r["last_text"] or "", "last_sender": r["last_sender"] or ""})
        return found

    def llm_cost_for(self, sources: tuple[str, ...]) -> float:
        marks = ", ".join("?" * len(sources))
        return self._db.execute(
            "SELECT COALESCE(SUM(l.rupees), 0) FROM llm_calls l JOIN conversations c ON c.id = l.conversation_id "
            f"WHERE json_extract(c.data, '$.source') IN ({marks})", sources).fetchone()[0]

    def add_event(self, awb: str, event: str, detail: str = "") -> None:
        self._db.execute("INSERT INTO timeline_events (awb, event, detail, at) VALUES (?, ?, ?, ?)",
                         (awb, event, detail, self._now()))

    def timeline(self, awb: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self._db.execute(
            "SELECT event, detail, at FROM timeline_events WHERE awb = ? ORDER BY id", (awb,))]
