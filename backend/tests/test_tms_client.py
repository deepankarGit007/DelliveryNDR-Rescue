import asyncio
import logging
from datetime import date

import httpx
import pytest

from app.tms import (RateLimiter, TMSClient, TMSMismatch, TMSRejected, TMSUnavailable,
                     limiter_for)
from fake_tms import FakeTMS

TUESDAY = date(2026, 12, 22)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds


def make(tms, clock=None, **kwargs):
    clock = clock or Clock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)
    return TMSClient("https://tms.test", "secret-key", limiter=limiter, transport=tms,
                     sleep=clock.sleep, today=lambda: TUESDAY, **kwargs)


def book(client, key="k1", day=date(2026, 12, 23)):
    return client.schedule_reattempt("AWB1", day, "evening", idempotency_key=key)


@pytest.mark.parametrize("fault", ["lost", "lost_500", "truncated"])
def test_lost_response_books_only_once(fault):
    tms = FakeTMS()
    tms.faults.extend([fault, fault])
    asyncio.run(book(make(tms)))
    assert len(tms.requests) == 3
    assert {r.headers["Idempotency-Key"] for r in tms.requests} == {"k1"}
    assert tms.applied == [("/v1/shipments/AWB1/reattempt",
                            {"date": "2026-12-23", "slot": "evening", "note": ""})]


def test_same_key_after_giving_up_still_books_once():
    tms = FakeTMS()
    tms.faults.extend(["lost"] * 6)
    with pytest.raises(TMSUnavailable):
        asyncio.run(book(make(tms)))
    asyncio.run(book(make(tms)))  # as after a restart
    assert len(tms.applied) == 1


def test_reused_key_for_another_date_is_caught():
    # The TMS answers 200 here but keeps the first booking.
    client = make(FakeTMS())
    asyncio.run(book(client))
    with pytest.raises(TMSMismatch):
        asyncio.run(book(client, day=date(2026, 12, 24)))


def test_other_writes_return_the_new_state():
    async def run():
        c = make(FakeTMS())
        a = await c.update_address("A", line1="Flat 1", landmark="ATM", city="Pune",
                                   pincode="411021", idempotency_key="1")
        assert a.address.pincode == "411021" and a.next_attempt is None
        assert (await c.switch_to_prepaid("B", idempotency_key="2")).payment_mode == "PREPAID_PENDING"
        assert (await c.start_rto("C", "refused", idempotency_key="3")).status == "RTO_CONFIRMED"
        assert (await c.opt_out("D", idempotency_key="4")).opted_out

    asyncio.run(run())


def test_write_without_key_is_refused():
    tms = FakeTMS()
    with pytest.raises(ValueError):
        asyncio.run(book(make(tms), key=""))
    assert tms.requests == []


def test_backs_off_longer_each_time():
    tms, clock = FakeTMS(), Clock()
    tms.faults.extend(["500"] * 4)
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    client = make(tms, clock)
    client._sleep = sleep
    asyncio.run(book(client))
    assert len(waits) == 4
    for wait, ceiling in zip(waits, [0.5, 1, 2, 4]):
        assert ceiling / 2 <= wait <= ceiling


def test_429_waits_for_retry_after():
    tms, clock = FakeTMS(), Clock()
    tms.faults.append("429")
    asyncio.run(book(make(tms, clock)))
    assert clock.now == 7
    assert len(tms.applied) == 1


def test_4xx_is_not_retried():
    tms = FakeTMS()
    tms.faults.append("422")
    with pytest.raises(TMSRejected) as err:
        asyncio.run(book(make(tms)))
    assert (err.value.status, err.value.code) == (422, "NOT_SERVICEABLE")
    assert len(tms.requests) == 1


def test_reads_every_page_despite_failures():
    tms = FakeTMS(ndr_count=120)
    tms.faults.extend(["500", None, "lost"])

    async def collect():
        return [n.ndr_id async for n in make(tms).iter_ndrs()]

    ids = asyncio.run(collect())
    assert ids == [f"NDR{i}" for i in range(120)]


def test_unreadable_ndr_does_not_hide_the_others(caplog):
    tms = FakeTMS(ndr_count=3)
    del tms.ndrs[1]["address"]

    async def collect():
        return [n.ndr_id async for n in make(tms).iter_ndrs()]

    assert asyncio.run(collect()) == ["NDR0", "NDR2"]
    assert "skipped unreadable NDR NDR1" in caplog.text


def test_unexpected_reply_to_a_write_leaks_nothing():
    class Odd(FakeTMS):
        def _handle(self, request):
            return {**super()._handle(request), "status": None}

    with pytest.raises(TMSUnavailable) as err:
        asyncio.run(book(make(Odd())))
    assert "Test Road" not in str(err.value) and err.value.__suppress_context__


def test_garbled_reply_and_408_are_retried():
    class Garbled(FakeTMS):
        async def handle_async_request(self, request):
            response = await super().handle_async_request(request)
            if len(self.requests) == 1:
                raise httpx.DecodingError("cut off")
            return httpx.Response(408) if len(self.requests) == 2 else response

    tms = Garbled()
    asyncio.run(book(make(tms)))
    assert (len(tms.requests), len(tms.applied)) == (3, 1)


def test_get_ndr_by_awb():
    tms = FakeTMS(ndr_count=3)
    assert asyncio.run(make(tms).get_ndr("AWB2")).ndr_id == "NDR2"
    assert asyncio.run(make(tms).get_ndr("NOPE")) is None


@pytest.mark.parametrize("day", [date(2026, 12, 21), date(2026, 12, 26)])
def test_date_outside_window_is_refused(day):
    with pytest.raises(ValueError):
        asyncio.run(book(make(FakeTMS()), day=day))


def test_sunday_is_refused():
    client = make(FakeTMS())
    client._today = lambda: date(2026, 12, 25)
    with pytest.raises(ValueError, match="Sunday"):
        asyncio.run(book(client, day=date(2026, 12, 27)))


def test_never_more_than_30_in_any_minute():
    clock = Clock()
    limiter, sent = RateLimiter(clock=clock, sleep=clock.sleep), []

    async def run():
        for _ in range(95):
            await limiter.acquire()
            sent.append(clock.now)
            clock.now += 0.5

    asyncio.run(run())
    assert all(sum(t <= s < t + 60 for s in sent) <= 30 for t in sent)


def test_polling_leaves_room_for_writes():
    clock = Clock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)

    async def run():
        for _ in range(20):
            await limiter.acquire(background=True)
        for _ in range(10):
            await limiter.acquire()
        assert clock.now == 0
        await limiter.acquire(background=True)
        assert clock.now == 60

    asyncio.run(run())


def test_clients_with_the_same_key_share_a_limiter():
    assert limiter_for("https://a", "k") is limiter_for("https://a", "k")
    assert limiter_for("https://a", "k") is not limiter_for("https://a", "other")


def test_logs_and_reprs_hold_no_customer_data(caplog):
    caplog.set_level(logging.DEBUG, logger="app")
    tms = FakeTMS(ndr_count=1)
    tms.faults.extend(["500"])

    async def run():
        client = make(tms)
        await client.check_pincode("400013")
        return await client.get_ndr("AWB0")

    text = repr(asyncio.run(run())) + caplog.text
    assert "check_pincode failed" in caplog.text
    for secret in ["400013", "9000000000", "Test Person", "Test Road", "secret-key"]:
        assert secret not in text
