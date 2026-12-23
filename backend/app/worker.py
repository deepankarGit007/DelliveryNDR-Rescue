"""Background work: contact new NDRs, remind silent customers, finish unconfirmed writes."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Awaitable, Callable

from .agent.flow import Agent
from .connections import Connections
from .tms import TMSError, TMSRejected

log = logging.getLogger(__name__)
# Nobody gets a first message or a reminder at night. An assumption, see docs/discovery.md.
FIRST_HOUR, LAST_HOUR = 8, 21
TICK_SECONDS = 30


class Worker:
    def __init__(self, agent: Agent, connections: Connections, *, poll_seconds: int = 300,
                 contact_within: timedelta = timedelta(hours=24), reminder_after: timedelta = timedelta(hours=2)):
        self.agent, self.connections = agent, connections
        self.poll_seconds, self.contact_within, self.reminder_after = poll_seconds, contact_within, reminder_after

    def daytime(self) -> bool:
        return FIRST_HOUR <= self.agent.now().hour < LAST_HOUR

    async def poll(self) -> int:
        """Start a conversation for each fresh NDR we have not seen. Returns how many."""
        started = 0
        if self.connections.own is None or not self.daytime():
            return started
        async for ndr in self.connections.own.iter_ndrs():
            too_old = self.agent.now() - ndr.attempted_at > self.contact_within
            # An NDR stays in the open list after an address fix or a STOP,
            # so our own records decide, not the list.
            if too_old or self.agent.store.latest_for_ndr(ndr.ndr_id):
                continue
            if not self.daytime():
                break
            # The TMS also knows about a STOP given elsewhere, or before our records began.
            try:
                shipment = await self.connections.own.get_shipment(ndr.awb, background=True)
            except TMSRejected:
                log.error("no shipment record for %s", ndr.ndr_id)
                continue  # one bad row must not hold up the others
            if self.agent.store.latest_for_ndr(ndr.ndr_id):
                continue  # someone opened this chat while we waited for the TMS
            _, texts = self.agent.start(ndr, opted_out=shipment.opted_out)
            started += bool(texts)
        return started

    async def remind(self) -> None:
        if self.daytime():
            for conversation_id in self.agent.store.silent_for(self.reminder_after):
                await self.agent.remind(conversation_id)

    async def finish_writes(self) -> None:
        for ndr_id in self.agent.ledger.pending():
            conversation_id = self.agent.store.latest_for_ndr(ndr_id)
            c = self.agent.store.load(conversation_id) if conversation_id else None
            tms = self.connections.of(c) if c else None
            if tms:
                await self.agent.finish_pending(c.id, tms)

    async def run(self) -> None:
        jobs = [self._repeat(self.remind, TICK_SECONDS), self._repeat(self.finish_writes, TICK_SECONDS)]
        if self.poll_seconds > 0 and self.connections.own:
            jobs.append(self._repeat(self.poll, self.poll_seconds))
        await asyncio.gather(*jobs)

    @staticmethod
    async def _repeat(job: Callable[[], Awaitable[object]], seconds: float) -> None:
        while True:
            try:
                await job()
            except TMSError as exc:
                log.warning("%s: %s", job.__name__, exc)
            except Exception as exc:  # one bad round must not stop the worker
                # Only the type is logged: the text may quote customer data.
                log.error("%s stopped early: %s", job.__name__, type(exc).__name__)
            await asyncio.sleep(seconds)
