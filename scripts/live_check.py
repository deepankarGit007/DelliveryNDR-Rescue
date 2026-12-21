"""Check the TMS client against the real sandbox. Takes 1 to 3 minutes.

Reads every open NDR, then books one re-attempt while throwing away the TMS's
first reply, and checks that the TMS holds exactly one new booking.
"""
import asyncio
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.tms import Slot, TMSClient  # noqa: E402
from app.tms.client import today_ist  # noqa: E402


class LoseFirstBookingReply(httpx.AsyncHTTPTransport):
    lost = 0

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        if request.url.path.endswith("/reattempt") and response.is_success and not self.lost:
            self.lost += 1
            await response.aclose()
            raise httpx.ReadTimeout("reply thrown away on purpose", request=request)
        return response


def settings() -> dict:
    lines = (ROOT / ".env").read_text().splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def bookings(shipment) -> int:
    return sum(e.event == "REATTEMPT_SCHEDULED" for e in shipment.timeline)


async def main() -> int:
    env, transport = settings(), LoseFirstBookingReply()
    async with TMSClient(env["TMS_BASE_URL"], env["TMS_API_KEY"], transport=transport) as tms:
        total = (await tms.list_ndrs(per_page=1)).total
        print(f"Reading {total} open NDRs (pauses to respect the rate limit)...")
        ndrs = [n async for n in tms.iter_ndrs()]
        read_ok = len(ndrs) == total
        print(f"{'PASS' if read_ok else 'FAIL'}  read {len(ndrs)} of {total}")

        awb = ndrs[-1].awb
        day = today_ist() + timedelta(days=1)
        if day.weekday() == 6:
            day += timedelta(days=1)
        before = bookings(await tms.get_shipment(awb))
        await tms.schedule_reattempt(awb, day, Slot.EVENING, "live check",
                                     idempotency_key=f"live-check-{uuid.uuid4()}")
        after = await tms.get_shipment(awb)
        booked = after.next_attempt
        once_ok = (transport.lost == 1 and bookings(after) - before == 1
                   and (booked.date, booked.slot) == (day, Slot.EVENING))
        print(f"{'PASS' if once_ok else 'FAIL'}  first reply lost, "
              f"{bookings(after) - before} new booking on {awb}")
    return 0 if read_ok and once_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
