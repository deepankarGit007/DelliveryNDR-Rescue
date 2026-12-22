"""Saved record of every change we ask the TMS to make.

The TMS only ignores repeats that carry the same idempotency key. So one
customer decision must have one key, even if the customer says "yes" twice or
the app restarts halfway. The key is saved here before the TMS is called.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from collections import defaultdict
from datetime import date
from typing import Any, Optional

from .tms import Shipment, TMSClient, TMSMismatch, TMSRejected

# A newer decision replaces older ones in its group: after "return it",
# an unfinished re-attempt must not be sent any more.
GROUPS = {"reattempt": "delivery", "rto": "delivery", "address": "address",
          "prepaid": "prepaid", "opt_out": "opt_out"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS write_ledger (
    id INTEGER PRIMARY KEY,
    ndr_id TEXT NOT NULL,
    awb TEXT NOT NULL,
    grp TEXT NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, done, failed, superseded
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


class WriteLedger:
    """Used by one process; writes for the same NDR run one at a time."""

    def __init__(self, path: str):
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute(SCHEMA)
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def apply(
        self, tms: TMSClient, ndr_id: str, awb: str, action: str, payload: dict[str, Any]
    ) -> Optional[Shipment]:
        """Carry out a decision once. Returns None if it was already done.

        On TMSUnavailable the row stays pending, and the next call with the same
        decision, or `resume`, continues with the same key.
        """
        async with self._locks[ndr_id]:
            row = self._decide(ndr_id, awb, action, payload)
            return None if row["status"] == "done" else await self._send(tms, row)

    def pending(self) -> list[str]:
        rows = self._db.execute(
            "SELECT DISTINCT ndr_id FROM write_ledger WHERE status = 'pending' ORDER BY id")
        return [row["ndr_id"] for row in rows]

    async def resume(self, tms: TMSClient, ndr_id: str) -> list[str]:
        """Finish what was left pending for an NDR. Returns the actions that went through."""
        async with self._locks[ndr_id]:
            rows = self._db.execute(
                "SELECT * FROM write_ledger WHERE ndr_id = ? AND status = 'pending' ORDER BY id",
                (ndr_id,)).fetchall()
            for row in rows:
                await self._send(tms, row)
            return [row["action"] for row in rows]

    def _decide(self, ndr_id: str, awb: str, action: str, payload: dict[str, Any]) -> sqlite3.Row:
        group, body = GROUPS[action], json.dumps(payload, sort_keys=True, ensure_ascii=False)
        latest = self._db.execute(
            "SELECT * FROM write_ledger WHERE ndr_id = ? AND grp = ? ORDER BY id DESC LIMIT 1",
            (ndr_id, group)).fetchone()
        if (latest and latest["status"] in ("pending", "done")
                and (latest["action"], latest["payload"]) == (action, body)):
            return latest
        self._db.execute("BEGIN IMMEDIATE")
        try:
            self._db.execute(
                "UPDATE write_ledger SET status = 'superseded' "
                "WHERE ndr_id = ? AND grp = ? AND status = 'pending'", (ndr_id, group))
            row = self._db.execute(
                "INSERT INTO write_ledger (ndr_id, awb, grp, action, payload, idempotency_key) "
                "VALUES (?, ?, ?, ?, ?, ?) RETURNING *",
                (ndr_id, awb, group, action, body, str(uuid.uuid4()))).fetchone()
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        return row

    async def _send(self, tms: TMSClient, row: sqlite3.Row) -> Shipment:
        try:
            result = await _call(tms, row)
        except (TMSRejected, TMSMismatch, ValueError) as exc:
            self._finish(row, "failed", getattr(exc, "code", "") or type(exc).__name__)
            raise
        self._finish(row, "done")
        return result

    def _finish(self, row: sqlite3.Row, status: str, error: Optional[str] = None) -> None:
        self._db.execute("UPDATE write_ledger SET status = ?, error = ? WHERE id = ?",
                         (status, error, row["id"]))


async def _call(tms: TMSClient, row: sqlite3.Row) -> Shipment:
    awb, action, key = row["awb"], row["action"], row["idempotency_key"]
    data = json.loads(row["payload"])
    if action == "reattempt":
        return await tms.schedule_reattempt(
            awb, date.fromisoformat(data["date"]), data["slot"], data.get("note", ""),
            idempotency_key=key)
    if action == "address":
        return await tms.update_address(awb, **data, idempotency_key=key)
    if action == "prepaid":
        return await tms.switch_to_prepaid(awb, idempotency_key=key)
    if action == "rto":
        return await tms.start_rto(awb, data["reason"], idempotency_key=key)
    return await tms.opt_out(awb, idempotency_key=key)
