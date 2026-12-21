"""Play the 300 sample conversations through the API and score the outcome.

    python -m evals.run

The TMS is a fake that also loses replies to writes that worked. A conversation
passes when the TMS ends up exactly as the gold outcome says, with no extra
write, and the replies are in the customer's language and promise nothing.
The pincode check only knows that a real pincode has 6 digits.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "tests")]

from app.agent.flow import Agent  # noqa: E402
from app.agent.understand import detect_language, norm  # noqa: E402
from app.config import Settings  # noqa: E402
from app.ledger import WriteLedger  # noqa: E402
from app.main import create_app  # noqa: E402
from app.store import Store  # noqa: E402
from app.tms import RateLimiter, TMSClient  # noqa: E402
from app.tms.client import IST  # noqa: E402
from fake_tms import FakeTMS, ndr  # noqa: E402

PROMISE = re.compile(r"\d+ ?%|(?:will|can) (?:give|offer|get) (?:you )?(?:a )?(?:discount|refund)")


class Player:
    """One customer talking to the app through the eval endpoints."""

    def __init__(self, now: datetime, reason="CUSTOMER_NOT_REACHABLE", language=None, city="Mumbai",
                 brand="Plum", remark="No answer", faults=()):
        self.tms, self.now = FakeTMS(1), now
        row = self.tms.ndrs[0]
        row.update(reason_code=reason, brand=brand, courier_remark=remark)
        row["customer"]["preferred_language"] = language
        row["address"]["city"] = city
        self.faults = faults
        self.agent = Agent(Store(":memory:"), WriteLedger(":memory:"), now=lambda: self.now)
        self.elapsed = 0.0

        async def sleep(seconds: float) -> None:
            self.elapsed += seconds

        def make_tms(key: str) -> TMSClient:
            limiter = RateLimiter(clock=lambda: self.elapsed, sleep=sleep)
            return TMSClient("https://tms.test", key, limiter=limiter, transport=self.tms,
                             sleep=sleep, today=lambda: self.now.date())

        app = create_app(Settings("https://tms.test", ":memory:", True), self.agent, make_tms)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://app")
        self.id = ""

    async def start(self) -> list[str]:
        reply = await self.http.post("/api/eval/conversations", json={"awb": "AWB0", "tms_api_key": "k"})
        reply.raise_for_status()
        self.id = reply.json()["conversation_id"]
        self.tms.faults.extend(self.faults)
        return [m["text"] for m in reply.json()["messages"]]

    async def say(self, text: str) -> list[str]:
        reply = await self.http.post(f"/api/eval/conversations/{self.id}/messages", json={"text": text})
        reply.raise_for_status()
        return [m["text"] for m in reply.json()["messages"]]

    @property
    def writes(self) -> list[tuple[str, dict]]:
        return [(path.rsplit("/", 1)[1], body) for path, body in self.tms.applied]

    @property
    def status(self) -> str:
        return self.agent.store.load(self.id).status


async def play(row: dict, now: datetime, rng: random.Random) -> list[str]:
    """Problems found, empty when the conversation passes."""
    gold, action = row["gold"], row["gold"]["action"]
    faults = [rng.choice(["lost", "lost_500", "500", None, None]) for _ in range(6)]
    p = Player(now, row["reason_code"], row["language"], row["city"], row["brand"], faults=faults)
    replies = await p.start()
    for turn in row["customer_turns"]:
        replies += await p.say(turn)
    if action == "no_reply":
        reminders = [await p.agent.remind(p.id) for _ in range(3)]
        replies += reminders[0]
        if [len(r) for r in reminders] != [1, 0, 0] or p.status != "handoff":
            return ["not exactly one reminder and then the desk"]

    want = {
        "reattempt": lambda: [("reattempt", {"date": (now.date() + timedelta(gold["day_offset"])).isoformat(),
                                             "slot": gold["slot"]})],
        "address_update": lambda: [("address", {k: gold[k] for k in ("line1", "landmark", "pincode")})],
        "prepaid": lambda: [("payment-mode", {"mode": "prepaid"})],
        "rto": lambda: [("rto", {})],
        "opt_out": lambda: [("opt-out", {})],
    }.get(action, lambda: [])()
    problems = []
    if len(p.writes) != len(want) or any(
            name != wanted or not body.items() >= fields.items()
            for (name, body), (wanted, fields) in zip(p.writes, want)):
        problems.append(f"TMS writes {p.writes}, wanted {want}")
    if action == "opt_out" and await p.say("hello?"):
        problems.append("sent a message after STOP")
    if action == "close_politely" and p.status != "closed":
        problems.append("did not close")
    if any(PROMISE.search(norm(text)) for text in replies):
        problems.append("promised money")
    if any(detect_language(norm(text)) != row["language"] for text in replies):
        problems.append("wrong language")
    return problems


async def score(now: datetime, seed: int = 1) -> tuple[Counter, Counter, list[str]]:
    rows = [json.loads(line) for line in (HERE / "data/sample_conversations.jsonl").read_text().splitlines()]
    total, passed, failures, rng = Counter(), Counter(), [], random.Random(seed)
    for row in rows:
        offset = row["gold"].get("day_offset")
        if offset and (now.date() + timedelta(offset)).weekday() == 6:
            continue  # the gold day is a Sunday, which the TMS refuses
        problems = await play(row, now, rng)
        for group in (row["gold"]["action"], "language " + row["language"]):
            total[group] += 1
            passed[group] += not problems
        if problems:
            failures.append(f"{row['conversation_id']} {row['customer_turns']}: {'; '.join(problems)}")
    return total, passed, failures


if __name__ == "__main__":
    logging.disable(logging.WARNING)  # the fake TMS fails on purpose
    total, passed, failures = asyncio.run(score(datetime.combine(date(2026, 12, 22), datetime.min.time(), IST).replace(hour=11)))
    for group in total:
        print(f"{group:20} {passed[group]:3} / {total[group]}")
    count = sum(n for g, n in total.items() if not g.startswith("language"))
    print(f"{'all':20} {count - len(failures):3} / {count}")
    for failure in failures:
        print(failure)
    sys.exit(bool(failures))
