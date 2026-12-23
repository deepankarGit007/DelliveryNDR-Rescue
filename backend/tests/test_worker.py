"""The poller, reminders and late writes, with a clock the test controls."""
import asyncio
from datetime import datetime, timedelta

import pytest

from app.agent.flow import Agent
from app.connections import Connections
from app.ledger import WriteLedger
from app.store import Store
from app.tms import RateLimiter, TMSClient
from app.tms.client import IST
from app.worker import Worker
from fake_tms import FakeTMS

NOW = datetime(2026, 12, 22, 11, tzinfo=IST)


class World:
    def __init__(self, ndrs=3, hours_old=1):
        self.now, self.elapsed = NOW, 0.0
        self.tms = FakeTMS(ndrs)
        for row in self.tms.ndrs:
            row["attempted_at"] = (NOW - timedelta(hours=hours_old)).isoformat()

        async def sleep(seconds):
            self.elapsed += seconds

        def make(key):
            return TMSClient("https://tms.test", key, transport=self.tms, sleep=sleep, today=lambda: self.now.date(),
                             limiter=RateLimiter(clock=lambda: self.elapsed, sleep=sleep))

        self.agent = Agent(Store(":memory:", clock=lambda: self.now), WriteLedger(":memory:"), now=lambda: self.now)
        self.connections = Connections(make, "own-key")
        self.worker = Worker(self.agent, self.connections)

    def chat(self, i=0):
        return self.agent.store.load(self.agent.store.latest_for_ndr(f"NDR{i}"))

    def said(self, i=0):
        return [m["text"] for m in self.agent.store.messages(self.chat(i).id) if m["sender"] == "bot"]

    async def say(self, text, i=0):
        return await self.agent.reply(self.chat(i).id, text, self.connections.own)


def test_each_fresh_ndr_is_contacted_once():
    async def run():
        w = World(ndrs=120)
        assert [await w.worker.poll(), await w.worker.poll()] == [120, 0]
        w.tms.ndrs.append({**w.tms.ndrs[0], "ndr_id": "NDR900", "awb": "AWB900"})
        assert await w.worker.poll() == 1

    asyncio.run(run())


def test_old_ndrs_are_left_to_the_desk():
    assert asyncio.run(World(hours_old=30).worker.poll()) == 0


@pytest.mark.parametrize("hour, contacted", [(7, 0), (8, 3), (20, 3), (21, 0), (2, 0)])
def test_nobody_is_contacted_at_night(hour, contacted):
    w = World()
    w.now = NOW.replace(hour=hour)
    assert asyncio.run(w.worker.poll()) == contacted


def test_one_reminder_then_the_desk():
    async def run():
        w = World(1)
        await w.worker.poll()
        counts = []
        for minutes in (60, 59, 2, 119, 2, 600):
            w.now += timedelta(minutes=minutes)
            await w.worker.remind()
            counts.append((len(w.said()), w.chat().status))
        assert counts == [(1, "open"), (1, "open"), (2, "open"), (2, "open"), (2, "handoff"), (2, "handoff")]

    asyncio.run(run())


def test_no_reminder_at_night():
    async def run():
        w = World(1)
        await w.worker.poll()
        w.now = NOW.replace(hour=23)
        await w.worker.remind()
        assert len(w.said()) == 1
        w.now = NOW.replace(hour=8) + timedelta(days=1)
        await w.worker.remind()
        assert len(w.said()) == 2

    asyncio.run(run())


def test_who_is_not_reminded():
    async def run():
        w = World(3)
        await w.worker.poll()
        await w.say("STOP", 0)
        await w.say("tomorrow evening", 1), await w.say("yes", 1)
        await w.say("you are useless", 2)
        before = [len(w.said(i)) for i in range(3)]
        w.now += timedelta(hours=3)
        await w.worker.remind()
        assert [len(w.said(i)) for i in range(3)] == before

    asyncio.run(run())


def test_unanswered_questions_are_followed_up():
    async def run():
        w = World(2)
        await w.worker.poll()
        await w.say("tomorrow evening", 0)                       # read back, no yes
        await w.say("online", 1), await w.say("yes", 1)          # paid online, no day chosen
        w.now += timedelta(hours=3)
        await w.worker.remind()
        assert "Is that correct?" in w.said(0)[-1] and "Which day" in w.said(1)[-1]

    asyncio.run(run())


def test_unconfirmed_write_is_finished_later_exactly_once():
    async def run():
        w = World(1)
        await w.worker.poll()
        await w.say("tomorrow evening")
        w.tms.faults.extend(["lost"] * 6)
        await w.say("yes")
        assert w.chat().status == "handoff"
        await w.worker.finish_writes()
        await w.worker.finish_writes()
        assert w.chat().status == "resolved" and w.chat().done == ["reattempt"]
        assert len(w.tms.applied) == 1 and w.agent.ledger.pending() == []

    asyncio.run(run())


def test_one_failing_job_does_not_stop_the_others():
    async def run():
        w, calls = World(1), []
        w.worker.poll_seconds = 1

        async def broken():
            calls.append(1)
            raise RuntimeError("boom")

        task = asyncio.create_task(w.worker._repeat(broken, 0))
        await asyncio.sleep(0.01)
        task.cancel()
        assert len(calls) > 1

    asyncio.run(run())


def test_stop_covers_the_customers_other_parcels():
    async def run():
        w = World(3)
        w.tms.ndrs[2]["customer"]["phone"] = "9111111111"
        w.tms.ndrs.pop(1)
        second = {**w.tms.ndrs[0], "ndr_id": "NDR7", "awb": "AWB7"}
        await w.worker.poll()
        await w.say("STOP", 0)
        w.tms.ndrs.append(second)
        await w.worker.poll()
        assert w.said(7) == [] and w.chat(7).status == "opted_out"
        assert len(w.said(2)) == 1  # another customer is not affected

    asyncio.run(run())


def test_no_reminder_about_a_second_parcel_after_stop():
    async def run():
        w = World(2)  # both parcels have the same phone number
        await w.worker.poll()
        await w.say("STOP", 0)
        w.now += timedelta(hours=3)
        await w.worker.remind()
        assert len(w.said(1)) == 1

    asyncio.run(run())


def test_a_stop_known_only_to_the_tms_is_obeyed():
    async def run():
        w = World(ndrs=3)
        for i, row in enumerate(w.tms.ndrs):
            row["customer"]["phone"] = f"900000000{i}"
        w.tms.shipment(w.tms.ndrs[1]["awb"])["opted_out"] = True
        assert await w.worker.poll() == 2
        assert w.said(1) == [] and w.chat(1).status == "opted_out"
        assert await w.worker.poll() == 0

    asyncio.run(run())
