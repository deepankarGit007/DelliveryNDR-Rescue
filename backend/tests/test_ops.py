"""The ops console through its API."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.agent.flow import Agent
from app.config import Settings
from app.connections import Connections
from app.ledger import WriteLedger
from app.main import create_app
from app.store import Store
from app.tms import RateLimiter, TMSClient
from app.worker import Worker
from fake_tms import FakeTMS, ndr
from test_flow import NOW, THU, WED

LOGIN = {"username": "desk", "password": "let-me-in"}


async def no_wait(_):
    pass


class Desk:
    def __init__(self, log_in=True, **settings):
        self.tms = FakeTMS()
        self.agent = Agent(Store(":memory:", clock=lambda: NOW), WriteLedger(":memory:"), now=lambda: NOW)
        settings = {"tms_api_key": "own", "demo_page": True, "ops_username": "desk", "ops_password": "let-me-in", **settings}
        self.web = TestClient(create_app(
            Settings("https://tms.test", ":memory:", True, **settings), self.agent,
            lambda key: TMSClient("https://tms.test", key, transport=self.tms, today=lambda: NOW.date(), sleep=no_wait,
                                  limiter=RateLimiter(sleep=no_wait, limit=10_000))))
        if log_in:
            assert self.web.post("/api/ops/login", json=LOGIN).status_code == 200

    def chat(self, *turns, reason="CUSTOMER_NOT_REACHABLE", language="en"):
        cid = self.web.post("/api/demo", json={"reason": reason, "language": language}).json()["conversation_id"]
        for t in turns:
            self.customer(cid, t)
        return cid

    def customer(self, cid, text):
        return self.web.post(f"/api/chat/{cid}/messages", json={"text": text}).json()

    def do(self, path, body=None):
        return self.web.post(f"/api/ops/{path}", json=body or {})

    def take(self, cid):
        assert self.do(f"conversations/{cid}/takeover").status_code == 200

    def see(self, cid):
        return self.web.get(f"/api/ops/conversations/{cid}").json()

    def listing(self, **query):
        return self.web.get("/api/ops/conversations", params=query).json()


# --- login ---

def test_nothing_is_visible_without_a_login():
    d = Desk(log_in=False)
    cid = d.chat("tomorrow evening")
    assert d.web.get("/api/ops/conversations").status_code == 401
    assert d.web.get(f"/api/ops/conversations/{cid}").status_code == 401
    for path in (f"conversations/{cid}/takeover", f"messages/{cid}", f"changes/{cid}"):
        assert d.do(path, {"text": "hi", "action": "rto"}).status_code == 401


@pytest.mark.parametrize("cookie", ["", "desk", "desk|9999999999|", "desk|9999999999|abc", "|||", "desk|1|x"])
def test_a_made_up_session_is_refused(cookie):
    d = Desk(log_in=False)
    d.web.cookies.set("ops_session", cookie)
    assert d.web.get("/api/ops/conversations").status_code == 401


def test_guessing_passwords_is_slowed_down():
    d = Desk(log_in=False)
    codes = [d.do("login", {"username": "desk", "password": str(i)}).status_code for i in range(12)]
    assert codes == [401] * 10 + [429] * 2


def test_console_is_off_without_a_password():
    d = Desk(log_in=False, ops_password="")
    assert d.web.get("/ops").status_code == 404 and d.do("login", {"username": "desk", "password": ""}).status_code == 404


# --- takeover ---

def test_the_bot_is_silent_while_a_person_answers():
    d = Desk()
    cid = d.chat("tomorrow evening")
    d.take(cid)
    before = len(d.see(cid)["messages"])
    d.customer(cid, "yes")
    assert len(d.see(cid)["messages"]) == before + 1 and d.tms.applied == []
    view = d.do(f"messages/{cid}", {"text": "Hello, this is Asha"}).json()
    assert view["messages"][-1]["sender"] == "agent"
    assert d.web.get(f"/api/chat/{cid}").json()["status"] == "agent"


def test_the_bot_carries_on_after_a_hand_back():
    d = Desk()
    cid = d.chat("what is this")
    d.take(cid)
    d.do(f"conversations/{cid}/handback")
    d.customer(cid, "tomorrow evening")
    d.customer(cid, "yes")
    assert [body["date"] for _, body in d.tms.applied] == [WED]


def test_stop_works_during_a_takeover_and_blocks_the_desk():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    d.customer(cid, "STOP")
    assert d.tms.applied[-1][0].endswith("/opt-out")
    assert d.do(f"messages/{cid}", {"text": "please wait"}).status_code == 409
    assert d.do(f"conversations/{cid}/takeover").status_code == 409
    assert d.see(cid)["state"] == "opted_out"


def test_replying_needs_a_takeover():
    d = Desk()
    cid = d.chat("hello")
    assert d.do(f"messages/{cid}", {"text": "hi"}).status_code == 409
    assert d.do(f"changes/{cid}", {"action": "rto"}).status_code == 409 and d.tms.applied == []


def test_a_message_about_money_must_be_confirmed():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    reply = d.do(f"messages/{cid}", {"text": "I can give you 10% off"})
    assert reply.status_code == 409 and reply.json()["detail"]["needs_confirmation"]
    assert d.do(f"messages/{cid}", {"text": "We cannot give a discount", "confirmed": True}).status_code == 200


def test_automated_tests_cannot_be_taken_over():
    d = Desk()
    d.chat()
    cid = d.web.post("/api/eval/conversations", json={"awb": "AWB0", "tms_api_key": "grader"}).json()["conversation_id"]
    assert d.do(f"conversations/{cid}/takeover").status_code == 409
    assert cid not in [r["id"] for r in d.listing()["rows"]] and cid in [r["id"] for r in d.listing(source="eval")["rows"]]


def test_no_reminder_while_a_person_has_the_chat():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    assert asyncio.run(d.agent.remind(cid)) == []


# --- desk changes ---

def test_the_desk_can_book_and_the_customer_is_told():
    d = Desk()
    cid = d.chat("hello", language="hinglish")
    d.take(cid)
    d.tms.faults.append("lost")
    view = d.do(f"changes/{cid}", {"action": "reattempt", "day": THU, "slot": "morning"}).json()
    assert len(d.tms.applied) == 1 and view["outcome"] == "reattempt" and view["mine"]
    assert view["messages"][-1]["text"].startswith("Ho gaya")
    assert [e["event"] for e in view["timeline"]][-3:] == ["TMS_REATTEMPT", "BOT_REPLIED", "DESK_CHANGED_DELIVERY"]


@pytest.mark.parametrize("body, code", [
    ({"action": "reattempt", "day": "2026-12-27", "slot": "morning"}, 409),
    ({"action": "reattempt", "day": "2026-12-22", "slot": "morning"}, 409),
    ({"action": "reattempt", "day": "soon", "slot": "morning"}, 422),
    ({"action": "address", "line1": "Flat 9", "landmark": "", "pincode": "999999"}, 409),
    ({"action": "address", "line1": "Flat 9", "landmark": "", "pincode": "40002"}, 422),
    ({"action": "refund"}, 422),
])
def test_bad_changes_are_refused(body, code):
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    assert d.do(f"changes/{cid}", body).status_code == code and d.tms.applied == []


def test_address_and_return_by_the_desk():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    d.do(f"changes/{cid}", {"action": "address", "line1": "Flat 9, Hill Road", "landmark": "", "pincode": "560038"})
    view = d.do(f"changes/{cid}", {"action": "rto"}).json()
    assert [p.rsplit("/", 1)[1] for p, _ in d.tms.applied] == ["address", "rto"]
    assert d.tms.applied[0][1]["city"] == "Bengaluru" and view["outcome"] == "rto"


def test_a_change_the_tms_never_confirmed_is_reported():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    before = len(d.see(cid)["messages"])
    d.tms.faults.extend(["500"] * 6)
    assert d.do(f"changes/{cid}", {"action": "reattempt", "day": WED, "slot": "evening"}).status_code == 409
    view = d.see(cid)
    assert view["timeline"][-1]["event"] == "DESK_CHANGE_FAILED" and len(view["messages"]) == before and view["mine"]


# --- list and numbers ---

def test_filters_and_counts():
    d = Desk()
    d.chat(reason="ADDRESS_ISSUE", language="ta")
    d.chat("talk to a human")
    d.chat("tomorrow evening", "yes")
    assert d.listing()["counts"] == {"waiting": 1, "handoff": 1, "resolved": 1}
    assert [r["state"] for r in d.listing(state="handoff,agent")["rows"]] == ["handoff"]
    assert d.listing(reason="ADDRESS_ISSUE")["total"] == d.listing(language="ta")["total"] == 1
    assert d.listing(q="awb1")["total"] == 1 and d.listing(q="test person")["total"] == 3 and d.listing(q="zzz")["total"] == 0


def test_metrics():
    d = Desk()
    assert d.listing()["metrics"]["rescued_percent"] is None
    d.chat("tomorrow evening", "yes")
    d.chat("return it", "yes")
    d.chat("online", "yes")
    d.chat("hello")
    d.agent.store.add_llm_call(d.chat(), 1000, 1000, 0.5)
    m = d.listing()["metrics"]
    assert (m["contacted"], m["replied"], m["resolved"], m["rescued"], m["rescued_percent"]) == (5, 4, 2, 1, 20.0)
    assert m["rupees_per_rescue"] == 0.5
    # The fake NDRs failed on 18 December at 18:53 IST; the test clock says 22 December, 11:00.
    assert m["minutes_to_resolve"] == pytest.approx(5287, abs=1)


def test_a_booking_after_a_return_counts_as_rescued():
    d = Desk()
    cid = d.chat("return it", "yes")
    assert d.listing()["metrics"]["rescued"] == 0
    d.customer(cid, "actually bring it tomorrow evening")
    d.customer(cid, "yes")
    assert d.listing()["metrics"]["rescued"] == 1


def test_the_desk_can_send_a_payment_link_and_send_it_again():
    d = Desk()
    cid = d.chat("i want to talk to a human")
    d.take(cid)
    d.tms.faults.append("lost")
    first = d.do(f"changes/{cid}", {"action": "prepaid"}).json()
    text = first["messages"][-1]["text"]
    assert "https://pay.test/" in text and "day" not in text.split("https")[1]  # the person asks for the day, not the bot
    assert first["link_sent"] and first["mine"] and len(d.tms.applied) == 1
    again = d.do(f"changes/{cid}", {"action": "prepaid"}).json()
    assert again["messages"][-1]["text"] == text and len(d.tms.applied) == 1
    assert [e["event"] for e in again["timeline"]].count("TMS_PREPAID") == 1


def test_booking_after_the_link_and_no_link_for_a_returned_order():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    d.do(f"changes/{cid}", {"action": "prepaid"})
    view = d.do(f"changes/{cid}", {"action": "reattempt", "day": THU, "slot": "morning"}).json()
    assert view["outcome"] == "reattempt" and view["link_sent"]
    d.do(f"changes/{cid}", {"action": "rto"})
    assert d.do(f"changes/{cid}", {"action": "prepaid"}).status_code == 409 and len(d.tms.applied) == 3


def test_no_payment_link_after_stop_or_without_taking_over():
    d = Desk()
    cid = d.chat("hello")
    assert d.do(f"changes/{cid}", {"action": "prepaid"}).status_code == 409
    d.take(cid)
    d.customer(cid, "STOP")
    applied = len(d.tms.applied)
    assert d.do(f"changes/{cid}", {"action": "prepaid"}).status_code == 409 and len(d.tms.applied) == applied


def test_the_bot_books_the_day_after_the_desk_sent_the_link():
    d = Desk()
    cid = d.chat("hello")
    d.take(cid)
    d.do(f"changes/{cid}", {"action": "prepaid"})
    assert d.do(f"conversations/{cid}/handback").json()["state"] == "waiting"
    d.customer(cid, "tomorrow evening")
    d.customer(cid, "yes")
    assert d.see(cid)["outcome"] == "reattempt"


# --- after a TMS outage ---

def finish(d):
    worker = Worker(d.agent, Connections(lambda key: TMSClient(
        "https://tms.test", key, transport=d.tms, today=lambda: NOW.date(), sleep=no_wait,
        limiter=RateLimiter(sleep=no_wait, limit=10_000)), "own"))
    asyncio.run(worker.finish_writes())


def test_a_stop_saved_late_is_not_a_rescue():
    d = Desk()
    cid = d.chat("hello")
    d.tms.faults.extend(["500"] * 6)
    d.customer(cid, "STOP")
    before = len(d.see(cid)["messages"])
    finish(d)
    m = d.listing()["metrics"]
    assert d.tms.applied[0][0].endswith("opt-out") and (m["resolved"], m["rescued"]) == (0, 0)
    assert d.see(cid)["state"] == "opted_out" and len(d.see(cid)["messages"]) == before


def test_the_customer_is_told_when_a_booking_is_saved_late():
    d = Desk()
    cid = d.chat("tomorrow evening")
    d.tms.faults.extend(["500"] * 6)
    d.customer(cid, "yes")
    finish(d)
    finish(d)
    view = d.see(cid)
    assert len(d.tms.applied) == 1 and view["state"] == "resolved" and view["outcome"] == "reattempt"
    assert [m["text"].startswith("Done.") for m in view["messages"][-2:]] == [False, True]
    d.customer(cid, "where is my order")
    assert "booked for" in d.see(cid)["messages"][-1]["text"]


def test_a_late_payment_change_does_not_lose_the_chosen_day():
    d = Desk()
    cid = d.chat("i will pay online, come tomorrow evening", reason="COD_NOT_READY")
    d.tms.faults.extend(["500"] * 6)
    d.customer(cid, "yes")
    assert d.tms.applied == []
    finish(d)
    last = d.see(cid)["messages"][-1]["text"]
    assert [p.rsplit("/", 1)[1] for p, _ in d.tms.applied] == ["payment-mode", "reattempt"]
    assert "https://pay.test/" in last and "booked" in last


def test_a_late_write_stays_silent_while_the_desk_has_the_chat():
    d = Desk()
    cid = d.chat("tomorrow evening")
    d.tms.faults.extend(["500"] * 6)
    d.customer(cid, "yes")
    d.take(cid)
    before = len(d.see(cid)["messages"])
    finish(d)
    view = d.see(cid)
    assert len(view["messages"]) == before and view["mine"] and view["outcome"] == "reattempt"


def test_one_reminder_ever_even_after_the_desk_hands_back():
    d = Desk()
    cid = d.chat()
    asyncio.run(d.agent.remind(cid))
    d.take(cid)
    d.do(f"conversations/{cid}/handback")
    asyncio.run(d.agent.remind(cid))
    view = d.see(cid)
    assert [e["event"] for e in view["timeline"]].count("REMINDER_SENT") == 1 and view["state"] == "handoff"


def test_the_poller_skips_chats_held_through_the_test_hooks_with_our_own_key():
    d = Desk()
    d.tms.ndrs.append({**d.tms.ndrs[0], "ndr_id": "NDR900", "awb": "AWB900",
                       "attempted_at": NOW.isoformat()} if d.tms.ndrs else ndr(900))
    awb = d.tms.ndrs[-1]["awb"]
    chat = d.web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "own"}).json()["conversation_id"]
    d.web.post(f"/api/eval/conversations/{chat}/messages", json={"text": "STOP"})
    connections = Connections(lambda key: TMSClient("https://tms.test", key, transport=d.tms, today=lambda: NOW.date(),
                                                    sleep=no_wait, limiter=RateLimiter(sleep=no_wait, limit=10_000)), "own")
    asyncio.run(Worker(d.agent, connections).poll())
    chats = [r["conversation"] for r in d.agent.store.rows() if r["conversation"].ndr["awb"] == awb]
    assert [c.id for c in chats] == [chat]


def test_the_strict_demo_brand_and_the_desk():
    d = Desk()
    cid = d.web.post("/api/demo", json={"reason": "CUSTOMER_REFUSED", "language": "en", "brand": "Sitara Demo"}).json()["conversation_id"]
    d.customer(cid, "return it")
    view = d.see(cid)
    assert view["state"] == "handoff" and view["brand"] == "Sitara Demo" and view["rules"]["tone"] == "formal"
    assert "does not let the bot return orders" in view["timeline"][-2]["detail"] + view["timeline"][-1]["detail"]
    d.take(cid)
    assert d.do(f"changes/{cid}", {"action": "rto"}).json()["outcome"] == "rto"  # a person may


def test_after_a_hand_back_the_customer_is_told_what_is_missing():
    d = Desk()
    cid = d.web.post("/api/demo", json={"reason": "COD_NOT_READY", "language": "en", "brand": "Sitara Demo"}).json()["conversation_id"]
    d.customer(cid, "can i pay online")
    d.take(cid)
    d.do(f"changes/{cid}", {"action": "prepaid"})
    m = d.listing()["metrics"]
    assert (m["resolved"], m["rescued"]) == (0, 0)  # no delivery day yet
    view = d.do(f"conversations/{cid}/handback").json()
    assert view["messages"][-1]["text"].startswith("One thing is still needed. Which day") and view["state"] == "waiting"
    d.customer(cid, "is there anything more?")
    assert d.see(cid)["messages"][-1]["text"].startswith("One thing is still needed. Which day")
    d.customer(cid, "tomorrow evening")
    d.customer(cid, "yes")
    d.customer(cid, "anything else?")
    last = d.see(cid)["messages"][-1]["text"]
    assert "booked for" in last and "Nothing more is needed" in last
    m = d.listing()["metrics"]
    assert (m["resolved"], m["rescued"]) == (1, 1)


def test_a_hand_back_with_nothing_open_stays_silent():
    d = Desk()
    cid = d.chat("tomorrow evening", "yes")
    d.take(cid)
    before = len(d.see(cid)["messages"])
    assert len(d.do(f"conversations/{cid}/handback").json()["messages"]) == before


def test_the_bot_sends_a_lost_link_once_more_and_then_asks_the_desk():
    d = Desk()
    cid = d.chat("i will pay online", "yes", "link is not opening", reason="COD_NOT_READY")
    view = d.see(cid)
    assert "link again: https://pay.test/" in view["messages"][-1]["text"] and view["state"] == "waiting"
    d.customer(cid, "still the link is not working")
    assert d.see(cid)["state"] == "handoff" and len(d.tms.applied) == 1


@pytest.mark.parametrize("reason, note", [("COD_NOT_READY", "did not have cash"), ("CUSTOMER_REFUSED", "Refused at door"),
                                          ("ADDRESS_ISSUE", "landmark needed"), ("FUTURE_DELIVERY_REQUESTED", "come later")])
def test_the_courier_note_of_a_demo_chat_fits_its_reason(reason, note):
    d = Desk()
    cid = d.web.post("/api/demo", json={"reason": reason, "language": "en"}).json()["conversation_id"]
    assert note in d.see(cid)["remark"]


def test_a_chat_closed_after_only_a_payment_link_is_not_resolved():
    d = Desk()
    cid = d.chat("i want to talk to a human", reason="COD_NOT_READY")
    d.take(cid)
    d.do(f"changes/{cid}", {"action": "prepaid"})
    d.do(f"conversations/{cid}/close")
    listing = d.listing()
    assert listing["counts"] == {"closed": 1} and listing["metrics"]["resolved"] == 0
    assert [r["id"] for r in d.listing(state="closed,opted_out")["rows"]] == [cid]
