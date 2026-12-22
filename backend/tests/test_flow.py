"""Whole conversations through the eval endpoints, checked by what the TMS ends up with."""
import asyncio
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.tms.client import IST  # noqa: E402
from evals.run import Player, score  # noqa: E402

NOW = datetime(2026, 12, 22, 11, tzinfo=IST)  # Tuesday, 11 am
WED, THU, FRI = "2026-12-23", "2026-12-24", "2026-12-25"
ADDRESS = "Flat 9, Hill Road, near Lake Mall, 400021"


def talk(*turns, reason="CUSTOMER_NOT_REACHABLE", language="en", now=NOW, **kwargs):
    async def run():
        p = Player(now, reason, language, **kwargs)
        await p.start()
        return p, [" ".join(await p.say(t)) for t in turns]
    return asyncio.run(run())


def short(p):
    """Writes as simple tuples."""
    keys = {"reattempt": ("date", "slot"), "address": ("line1", "landmark", "pincode"), "rto": (),
            "payment-mode": (), "opt-out": ()}
    return [(name, *(body[k] for k in keys[name])) for name, body in p.writes]


@pytest.mark.parametrize("day", range(7))
def test_all_samples_pass_on_every_weekday(day):
    _, _, failures = asyncio.run(score(NOW + timedelta(days=day), seed=day))
    assert failures == []


@pytest.mark.parametrize("reason, turns, writes", [
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening", "actually make it morning", "yes"], [("reattempt", WED, "morning")]),
    ("CUSTOMER_NOT_REACHABLE", ["kal shaam", "nahi", "parso subah", "haan"], [("reattempt", THU, "morning")]),
    ("CUSTOMER_NOT_REACHABLE", ["yes", "tomorrow", "evening", "yes", "yes"], [("reattempt", WED, "evening")]),
    ("CUSTOMER_NOT_REACHABLE", ["Sunday morning", "yes"], [("reattempt", FRI, "morning")]),
    ("CUSTOMER_NOT_REACHABLE", ["today morning", "yes"], [("reattempt", WED, "morning")]),
    ("CUSTOMER_NOT_REACHABLE", ["you idiots, come tomorrow evening", "yes"], [("reattempt", WED, "evening")]),
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening", "yes", "thursday evening instead", "yes"],
     [("reattempt", WED, "evening"), ("reattempt", THU, "evening")]),
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening", "you are useless", "shut up"], []),
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening"], []),
    ("CUSTOMER_REFUSED", ["I never ordered this", "I told you I did not order this!"], [("rto",)]),
    ("CUSTOMER_REFUSED", ["return it", "no, my brother ordered it, I want it", "tomorrow evening", "yes"],
     [("reattempt", WED, "evening")]),
    ("CUSTOMER_REFUSED", ["another day please", "tomorrow evening", "yes"], [("reattempt", WED, "evening")]),
    ("COD_NOT_READY", ["cash ready hai kal shaam ko aa jao", "haan"], [("reattempt", WED, "evening")]),
    ("COD_NOT_READY", ["online", "yes", "tomorrow evening", "yes"], [("payment-mode",), ("reattempt", WED, "evening")]),
    ("COD_NOT_READY", ["discount do to kal shaam ko le lunga", "haan"], [("reattempt", WED, "evening")]),
    ("ADDRESS_ISSUE", [ADDRESS, "no the pincode is 400022", "yes"],
     [("address", "Flat 9, Hill Road", "Lake Mall", "400022")]),
    ("ADDRESS_ISSUE", [ADDRESS + ". Come tomorrow evening", "yes"],
     [("address", "Flat 9, Hill Road", "Lake Mall", "400021"), ("reattempt", WED, "evening")]),
    ("ADDRESS_ISSUE", [ADDRESS.replace("400021", "999999"), "yes", "400021", "yes"],
     [("address", "Flat 9, Hill Road", "Lake Mall", "400021")]),
])
def test_outcome(reason, turns, writes):
    assert short(talk(*turns, reason=reason)[0]) == writes


def test_address_piece_by_piece():
    p, _ = talk("Flat 9, Hill Road", "near Lake Mall", "400099", "yes",
                reason="ADDRESS_ISSUE", remark="Pincode mismatch")
    assert short(p) == [("address", "Flat 9, Hill Road", "Lake Mall", "400099")]


def test_only_the_missing_landmark_is_needed():
    p, _ = talk("near SBI ATM", "yes", reason="ADDRESS_ISSUE", remark="Could not locate, landmark needed")
    assert short(p) == [("address", "1, Test Road", "SBI ATM", "400013")]


def test_nothing_is_sent_after_stop():
    async def run():
        p = Player(NOW)
        await p.start()
        assert len(await p.say("tomorrow evening")) == 1
        assert len(await p.say("STOP")) == 1
        assert await p.say("yes") == [] and await p.agent.remind(p.id) == []
        assert await p.start() == []  # a new conversation for the same shipment
        return p

    assert short(asyncio.run(run())) == [("opt-out",)]


def test_stop_counts_even_when_the_tms_is_down():
    p, replies = talk("STOP", "hello", faults=["500"] * 20)
    assert p.status == "opted_out" and replies[0] and not replies[1]


def test_no_false_success_when_the_tms_is_down():
    p, replies = talk("tomorrow evening", "yes", faults=["500"] * 20)
    assert "Done" not in replies[1] and p.status == "handoff"
    assert [k.split(":")[1] for k in p.agent.ledger.pending()] == ["NDR0"]


def test_reply_follows_the_customers_language():
    _, replies = talk("kal shaam ko bhej do", "कल सुबह", "நாளை மாலை", "make it tomorrow morning please")
    assert [r.split()[0] for r in replies] == ["Hum", "हम", "நாளை", "We"]


def test_gives_up_politely_when_it_does_not_understand():
    p, replies = talk("who won", "tell me a joke", "what is 2+2", "sing a song")
    assert p.status == "handoff" and replies[3] == ""


def test_timeline_records_each_step():
    p, _ = talk("tomorrow evening", "yes")
    events = [e["event"] for e in p.agent.store.timeline(p.agent.store.load(p.id).awb_key)]
    assert events == ["NDR_RECEIVED", "CONTACTED", "CUSTOMER_REPLIED", "BOT_REPLIED",
                      "CUSTOMER_REPLIED", "TMS_REATTEMPT", "BOT_REPLIED"]


def test_random_chatter_never_writes_without_a_yes():
    pieces = ["tomorrow", "evening", "return it", "online", ADDRESS, "useless", "discount", "nahi", "who won",
              "sunday", "999999", "kal", "landmark is SBI"]
    rng = random.Random(7)
    for _ in range(150):
        p, _ = talk(*rng.choices(pieces, k=6), reason=rng.choice(["ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY"]))
        # Saying "return it" twice is insisting, which counts as a yes.
        assert [w for w in short(p) if w != ("rto",)] == []


def test_eval_endpoints_need_the_flag_and_a_real_shipment():
    async def run():
        off = create_app(Settings("https://tms.test", ":memory:", False))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=off), base_url="http://app") as http:
            body = {"awb": "AWB0", "tms_api_key": "k"}
            assert (await http.post("/api/eval/conversations", json=body)).status_code == 404
            health = (await http.get("/health")).json()
            assert health["status"] == "ok" and health["data_since"] is None
        p = Player(NOW)
        body["awb"] = "NOPE"
        assert (await p.http.post("/api/eval/conversations", json=body)).status_code == 404
        assert (await p.http.post("/api/eval/conversations/x/messages", json={"text": "hi"})).status_code == 404

    asyncio.run(run())


def test_an_undecided_customer_gets_time_and_keeps_the_choice():
    p, replies = talk("tomorrow evening", "let me check with my wife", "yes")
    assert "take your time" in replies[1] and short(p) == [("reattempt", WED, "evening")]
    assert "aaram se" in talk("sochke batata hoon")[1][0]
