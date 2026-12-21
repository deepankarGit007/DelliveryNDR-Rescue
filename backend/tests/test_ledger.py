import asyncio

import pytest

from app.ledger import WriteLedger
from app.tms import TMSRejected, TMSUnavailable
from fake_tms import FakeTMS
from test_tms_client import make

WED = {"date": "2026-12-23", "slot": "evening"}
THU = {"date": "2026-12-24", "slot": "morning"}


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "ledger.db")


def book(ledger, tms, payload=WED, action="reattempt"):
    return ledger.apply(make(tms), "NDR1", "AWB1", action, payload)


def test_two_yeses_at_once_book_once(path):
    tms = FakeTMS()

    async def run():
        ledger = WriteLedger(path)
        await asyncio.gather(*(book(ledger, tms) for _ in range(5)))

    asyncio.run(run())
    assert len(tms.requests) == 1


def test_restart_after_lost_replies_books_once(path):
    tms = FakeTMS()
    tms.faults.extend(["lost"] * 6)
    with pytest.raises(TMSUnavailable):
        asyncio.run(book(WriteLedger(path), tms))
    ledger = WriteLedger(path)
    assert ledger.pending() == ["NDR1"]
    asyncio.run(ledger.resume(make(tms), "NDR1"))
    assert ledger.pending() == []
    assert len(tms.applied) == 1


def test_changed_mind_gets_a_new_key(path):
    tms = FakeTMS()

    async def run():
        ledger = WriteLedger(path)
        for payload in (WED, THU, WED):
            await book(ledger, tms, payload)

    asyncio.run(run())
    assert len({r.headers["Idempotency-Key"] for r in tms.requests}) == 3
    assert tms.shipments["AWB1"]["next_attempt"] == WED


def test_unfinished_booking_is_dropped_after_a_return(path):
    tms, ledger = FakeTMS(), WriteLedger(path)
    tms.faults.extend(["500"] * 6)
    with pytest.raises(TMSUnavailable):
        asyncio.run(book(ledger, tms))

    async def run():
        await book(ledger, tms, {"reason": "not wanted"}, "rto")
        await ledger.resume(make(tms), "NDR1")

    asyncio.run(run())
    assert [p for p, _ in tms.applied] == ["/v1/shipments/AWB1/rto"]


def test_refused_write_can_be_tried_again(path):
    tms, ledger = FakeTMS(), WriteLedger(path)
    tms.faults.append("422")
    with pytest.raises(TMSRejected):
        asyncio.run(book(ledger, tms))
    assert ledger.pending() == []


@pytest.mark.parametrize("action, payload", [
    ("address", {"line1": "Flat 1", "landmark": "ATM", "city": "Pune", "pincode": "411021"}),
    ("prepaid", {}), ("rto", {"reason": "refused"}), ("opt_out", {}),
])
def test_every_action_reaches_the_tms_once(path, action, payload):
    tms = FakeTMS()
    tms.faults.append("lost")

    async def run():
        ledger = WriteLedger(path)
        assert await book(ledger, tms, payload, action) is not None
        assert await book(ledger, tms, payload, action) is None

    asyncio.run(run())
    assert len(tms.applied) == 1
