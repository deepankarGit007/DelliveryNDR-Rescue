"""Play the customers of the chats the bot has just started, so the console has something to show.

    python scripts/fill_console.py https://your-app.url

The orders are real sandbox orders and the bot handles every message itself.
Only the customers are simulated, with the client's sample messages. About one
in five never answers. Test customers and chats with a reply are left alone,
so the script can be run again. It stops when no new chat comes for 7 minutes.
"""
import asyncio
import json
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

SAMPLES = Path(__file__).resolve().parent.parent / "backend/evals/data/sample_conversations.jsonl"
IST = timezone(timedelta(hours=5, minutes=30))
# The public demo login from the README. It opens made-up sandbox data only.
LOGIN = {"username": os.environ.get("OPS_USERNAME", "desk"), "password": os.environ.get("OPS_PASSWORD", "ndr-demo-2026")}
SILENT = 0.2
QUIET_SECONDS = 7 * 60  # the bot looks for new orders every 5 minutes
# An address or a payment change still needs a day.
BOOK = {"en": ["tomorrow evening", "yes"], "hinglish": ["kal shaam ko", "haan"], "hi": ["कल शाम को", "हाँ"], "ta": ["நாளை மாலை", "ஆம்"]}


def choose(chat: dict, today: datetime) -> tuple[str, list[str]]:
    """The same chat always gets the same customer, so a second run changes nothing."""
    rng = random.Random(chat["awb"])
    if rng.random() < SILENT:
        return "no answer", []
    rows = [json.loads(line) for line in SAMPLES.read_text(encoding="utf-8").splitlines()]
    fitting = [r for r in rows if (r["reason_code"], r["language"]) == (chat["reason"], chat["language"]) and r["customer_turns"]
               # "Day after tomorrow" must not fall on a Sunday.
               and (today + timedelta(days=r["gold"].get("day_offset") or 0)).weekday() != 6]
    if not fitting:
        return "no answer", []
    row = rng.choice(fitting)
    action = row["gold"]["action"]
    return action, row["customer_turns"] + (BOOK[chat["language"]] if action in ("address_update", "prepaid") else [])


async def play(http: httpx.AsyncClient, chat: dict, pause: float) -> str:
    action, turns = choose(chat, datetime.now(IST))
    for turn in turns:
        await asyncio.sleep(random.uniform(0.5, 1.5) * pause)
        reply = await http.post(f"/api/chat/{chat['id']}/messages", json={"text": turn})
        reply.raise_for_status()
        if reply.json()["status"] in ("handoff", "agent", "closed", "opted_out"):
            break
    return action


async def waiting(http: httpx.AsyncClient) -> list[dict]:
    rows, total = [], 1
    while len(rows) < total:
        reply = await http.get("/api/ops/conversations", params={"state": "waiting", "source": "feed", "offset": len(rows)})
        reply.raise_for_status()
        page = reply.json()
        rows, total = rows + page["rows"], page["total"]
        if not page["rows"]:
            break
    return [r for r in rows if r["customer"] != "Test Customer"]


async def fill(http: httpx.AsyncClient, quiet_seconds: float = QUIET_SECONDS, pause: float = 2.0, look_every: float = 20.0) -> Counter:
    reply = await http.post("/api/ops/login", json=LOGIN)
    if reply.status_code == 401:
        raise SystemExit("The console refused the login. Set OPS_USERNAME and OPS_PASSWORD.")
    reply.raise_for_status()
    seen, count, last_new = set(), Counter(), time.monotonic()
    while time.monotonic() - last_new < quiet_seconds:
        new = [c for c in await waiting(http) if c["id"] not in seen]
        for chat in new:
            seen.add(chat["id"])
            view = (await http.get(f"/api/chat/{chat['id']}")).json()
            if any(m["sender"] != "bot" for m in view["messages"]):
                continue  # someone is already talking here
            last_new = time.monotonic()
            action = await play(http, chat, pause)
            count[action] += 1
            print(f"{sum(count.values()):3}  {chat['brand']:18} {chat['reason']:26} {chat['language']:9} {action}", flush=True)
        await asyncio.sleep(look_every)
    return count


async def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    hour = datetime.now(IST).hour
    if not 8 <= hour < 21:
        print("The bot starts new chats between 8 am and 9 pm only, so there may be nothing to answer now.")
    # A lost reply is not sent again: the customer would say it twice.
    async with httpx.AsyncClient(base_url=sys.argv[1].rstrip("/"), timeout=300) as http:
        print("Waiting for the bot to start chats. This takes about 10 to 20 minutes; press Ctrl+C to stop.")
        count = await fill(http)
    print(f"\nAnswered {sum(count.values()) - count['no answer']} chats and left {count['no answer']} without an answer.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit("Stopped. You can run it again.")
