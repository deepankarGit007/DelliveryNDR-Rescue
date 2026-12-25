"""Play six conversations against the real TMS sandbox, through the eval endpoints.

Creates six test NDRs, then checks each shipment in the TMS. Takes 1 to 3 minutes.

    python scripts/live_chat.py                        # the code on this computer
    python scripts/live_chat.py https://your-app.url   # the deployed app
"""
import asyncio
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import httpx

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "backend"), str(Path(__file__).resolve().parent)]

from app.agent.flow import Agent  # noqa: E402
from app.config import Settings  # noqa: E402
from app.ledger import WriteLedger  # noqa: E402
from app.main import create_app  # noqa: E402
from app.store import Store  # noqa: E402
from app.tms import TMSClient  # noqa: E402
from app.tms.client import IST  # noqa: E402
from live_check import settings  # noqa: E402

ADDRESS = "Flat 302, Shanti Apartments, near SBI ATM, pincode 40002"
CASES = [
    ("CUSTOMER_NOT_REACHABLE", "hinglish", ["{day} shaam ko bhej do bhaiya", "haan"],
     lambda s, day: s.next_attempt and (s.next_attempt.date, s.next_attempt.slot.value) == (day, "evening")),
    ("ADDRESS_ISSUE", "en", [ADDRESS, "Sorry, it is 400021", "Yes, correct"],
     lambda s, day: (s.address.line1, s.address.pincode) == ("Flat 302, Shanti Apartments", "400021")),
    ("COD_NOT_READY", "hi", ["क्या मैं ऑनलाइन भुगतान कर सकता हूँ?", "हाँ"], lambda s, day: s.payment_mode.startswith("PREPAID")),
    ("CUSTOMER_REFUSED", "ta", ["எனக்கு வேண்டாம், திருப்பி அனுப்புங்கள்", "ஆம்"], lambda s, day: s.status.startswith("RTO")),
    ("CUSTOMER_NOT_REACHABLE", "en", ["STOP", "hello?"], lambda s, day: s.opted_out),
    ("COD_NOT_READY", "hinglish", ["Discount do toh le lunga"], lambda s, day: s.status == "NDR" and s.next_attempt is None),
]


async def create_ndr(http: httpx.AsyncClient, reason: str, language: str) -> str:
    for _ in range(6):
        reply = await http.post("/v1/sandbox/ndr", json={"reason_code": reason, "language": language,
                                                         "customer_name": "Test Customer"})
        if reply.is_success:
            return reply.json()["awb"]
        await asyncio.sleep(float(reply.headers.get("Retry-After", 2)))
    raise SystemExit(f"Could not create a test NDR: HTTP {reply.status_code}")


async def main() -> int:
    logging.disable(logging.WARNING)
    env = settings()
    url, key = env["TMS_BASE_URL"], env["TMS_API_KEY"]
    day, said = datetime.now(IST).date() + timedelta(days=1), "kal"
    if day.weekday() == 6:  # no deliveries on Sunday
        day, said = day + timedelta(days=1), "monday"
    if len(sys.argv) > 1:
        app_at = {"base_url": sys.argv[1].rstrip("/")}
    else:
        app = create_app(Settings(url, ":memory:", True), Agent(Store(":memory:"), WriteLedger(":memory:")))
        app_at = {"transport": httpx.ASGITransport(app=app), "base_url": "http://app"}
    failed = 0
    async with (httpx.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {key}"}, timeout=15) as sandbox,
                httpx.AsyncClient(**app_at, timeout=300) as http,
                TMSClient(url, key) as tms):
        for reason, language, turns, expected in CASES:
            awb = await create_ndr(sandbox, reason, language)
            reply = await http.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": key})
            if reply.status_code == 404:
                raise SystemExit("The eval endpoints are off. Set EVAL_HOOKS_ENABLED=true in the app's settings.")
            reply.raise_for_status()
            chat = reply.json()
            print(f"\n{reason} ({language})")
            for m in chat["messages"]:
                print("  Bot:     ", m["text"])
            for turn in (t.replace("{day}", said) for t in turns):
                print("  Customer:", turn)
                reply = await http.post(f"/api/eval/conversations/{chat['conversation_id']}/messages", json={"text": turn})
                reply.raise_for_status()
                for m in reply.json()["messages"]:
                    print("  Bot:     ", m["text"])
            ok = expected(await tms.get_shipment(awb), day)
            failed += not ok
            print("  PASS" if ok else "  FAIL", "- checked in the TMS")
    print(f"\n{len(CASES) - failed} of {len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
