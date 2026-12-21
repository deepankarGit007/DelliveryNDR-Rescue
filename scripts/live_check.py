"""Check the TMS code against the real sandbox. Takes 1 to 3 minutes.

1. Reads every open NDR.
2. Creates a fresh test NDR and reads it back.
3. Books it twice through the ledger while the TMS's first reply is thrown
   away, and checks that the TMS holds exactly one booking.
"""
import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.ledger import WriteLedger  # noqa: E402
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


def find_awb(value) -> str:
    if isinstance(value, dict):
        return value.get("awb") or next(filter(None, map(find_awb, value.values())), "")
    return ""


async def create_ndr(env, language) -> str:
    """The reply is printed because the docs do not describe it. The data is made up."""
    async with httpx.AsyncClient(base_url=env["TMS_BASE_URL"], timeout=15) as http:
        for _ in range(5):
            reply = await http.post(
                "/v1/sandbox/ndr", headers={"Authorization": f"Bearer {env['TMS_API_KEY']}"},
                json={"reason_code": "COD_NOT_READY", "language": language,
                      "customer_name": "Test Customer"})
            if reply.status_code < 500 and reply.status_code != 429:
                break
            await asyncio.sleep(float(reply.headers.get("Retry-After", 2)))
    print(f"      new NDR ({language}): HTTP {reply.status_code} {reply.text[:900]}")
    return find_awb(json.loads(reply.text)) if reply.is_success else ""


async def main() -> int:
    env, transport = settings(), LoseFirstBookingReply()
    async with TMSClient(env["TMS_BASE_URL"], env["TMS_API_KEY"], transport=transport) as tms:
        total = (await tms.list_ndrs(per_page=1)).total
        print(f"Reading {total} open NDRs (pauses to respect the rate limit)...")
        ndrs = [n async for n in tms.iter_ndrs()]
        read_ok = len(ndrs) == total
        print(f"{'PASS' if read_ok else 'FAIL'}  read {len(ndrs)} of {total}")

        awb = await create_ndr(env, "hinglish") or await create_ndr(env, "hi")
        ndr = await tms.get_ndr(awb) if awb else None
        new_ok = ndr is not None
        print(f"{'PASS' if new_ok else 'FAIL'}  created an NDR and read it back")
        if not new_ok:
            return 1

        day = today_ist() + timedelta(days=1)
        if day.weekday() == 6:
            day += timedelta(days=1)
        ledger, choice = WriteLedger(":memory:"), {"date": day.isoformat(), "slot": "evening"}
        for _ in range(2):
            await ledger.apply(tms, ndr.ndr_id, awb, "reattempt", choice)
        after = await tms.get_shipment(awb)
        booked = after.next_attempt
        once_ok = (transport.lost == 1 and bookings(after) == 1 and booked is not None
                   and (booked.date, booked.slot) == (day, Slot.EVENING))
        print(f"{'PASS' if once_ok else 'FAIL'}  first reply lost and customer said yes twice: "
              f"{bookings(after)} booking on {awb}")
    return 0 if read_ok and once_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
