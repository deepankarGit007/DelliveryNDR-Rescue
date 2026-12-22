import asyncio
import json

import httpx
from pathlib import Path

import pytest

from app.llm import LLM
from app.privacy import mask
from evals.run import Player
from test_flow import NOW, WED, short

NDR = {"customer": {"name": "Kavya Sharma", "phone": "9167021521"}, "address": {"line1": "108, Civil Lines", "city": "Mumbai"}}


class FakeModel(httpx.AsyncBaseTransport):
    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    async def handle_async_request(self, request):
        self.seen.append(json.loads(request.content))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": answer}}],
                                         "usage": {"prompt_tokens": 500, "completion_tokens": 20}})


def guess(meaning, day=-1, slot="none"):
    return json.dumps({"meaning": meaning, "day_offset": day, "slot": slot})


def talk(answers, *turns, reason="CUSTOMER_NOT_REACHABLE", language="en"):
    model = FakeModel(*answers)

    async def run():
        p = Player(NOW, reason, language)
        p.agent.llm = LLM("llm-key", "m", "https://llm.test/v1", transport=model)
        await p.start()
        return p, [" ".join(await p.say(t)) for t in turns]
    p, replies = asyncio.run(run())
    return p, replies, model


PUZZLE = "my exams get over on christmas eve, bring it then"


def test_guess_is_read_back_and_needs_a_yes():
    p, replies, model = talk([guess("reschedule", 1, "evening")], PUZZLE, "yes")
    assert "tomorrow (Wed 23 Dec), evening. Is that correct?" in replies[0]
    assert short(p) == [("reattempt", WED, "evening")] and len(model.seen) == 1


def test_the_model_alone_can_never_change_a_delivery():
    for first, second in [("reschedule", "agrees"), ("return_order", "return_order"), ("pay_online", "agrees")]:
        p, _, _ = talk([guess(first, 1, "evening"), guess(second)], PUZZLE, "blah blah blah blah blah")
        assert p.writes == []


def test_clear_messages_never_reach_the_model():
    _, _, model = talk([], "tomorrow evening", "yes", "thanks", "STOP")
    assert model.seen == []


@pytest.mark.parametrize("bad", [500, 401, 429, httpx.ReadTimeout("slow"), "not json", '{"meaning": "refund_them"}',
                                 guess("reschedule", 99), "null"])
def test_bot_still_answers_when_the_model_fails(bad):
    p, replies, _ = talk([bad], PUZZLE)
    assert "I can only help with your delivery" in replies[0] and p.writes == []


@pytest.mark.parametrize("meaning, expect", [
    ("return_order", "return this order"), ("pay_online", "online payment"), ("address_wrong", "house number"),
    ("discount_or_refund", "cannot offer"), ("wants_delivery", "Which day"), ("wants_human", "support team"),
    ("abuse", "I will stop here"), ("off_topic", "only help with your delivery"), ("unclear", "only help with your delivery"),
])
def test_each_meaning_gets_the_right_reply(meaning, expect):
    _, replies, _ = talk([guess(meaning)], PUZZLE)
    assert expect in replies[0]


def test_an_indirect_stop_opts_out():
    p, replies, _ = talk([guess("stop_messages")], "I would prefer silence from you people", "hello")
    assert short(p) == [("opt-out",)] and replies[1] == ""


def test_a_day_out_of_range_is_not_booked():
    p, replies, _ = talk([guess("reschedule", 9, "evening")], PUZZLE)
    assert "up to 3 days ahead" in replies[0]


def test_cost_is_recorded():
    p, _, _ = talk([guess("off_topic")], PUZZLE)
    calls, rupees = p.agent.store.llm_cost()
    assert calls == 1 and rupees == pytest.approx(0.0055)


def test_nothing_personal_is_sent_to_the_model():
    text = "Test Person here, my name is Ramesh, call 98765 43210 or mail a@b.com, I stay near Lotus Temple, Flat 9 Rose Villa"
    _, _, model = talk([guess("unclear")] * 3, text)
    sent = json.dumps(model.seen, ensure_ascii=False)
    for secret in ["Ramesh", "98765", "43210", "a@b.com", "Lotus", "Rose Villa", "Test Person", "9000000000", "AWB0", "Test Road"]:
        assert secret not in sent


@pytest.mark.parametrize("text, masked", [
    ("Kavya here", "[NAME] here"),
    ("call +91 91670 21521 now", "call [PHONE] now"),
    ("९१६७०२१५२१ पर कॉल", "[PHONE] पर कॉल"),
    ("mera naam Suresh hai", "mera naam [NAME] hai"),
    ("I am at Civil Lines", "I am at [ADDRESS]"),
    ("pay me on kavya@upi", "pay me on [ID]"),
    ("leave it near the gate please", "leave it near [ADDRESS]"),
    ("this is wrong, not today", "this is wrong, not today"),
    ("after 8 on 24 dec", "after 8 on 24 dec"),
    ("என் பெயர் குமார்", "என் பெயர் [NAME]"),
])
def test_mask(text, masked):
    assert mask(text, NDR) == masked


def test_no_sample_address_survives_masking():
    path = Path(__file__).parent.parent / "evals/data/sample_conversations.jsonl"
    ndr = {"customer": {"name": "Priya Singh"}, "address": {"line1": "12, MG Road"}}
    for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
        for turn in row["customer_turns"]:
            masked = mask(turn, ndr).lower()
            for part in ("line1", "landmark", "pincode"):
                value = row["gold"].get(part)
                assert not value or str(value).lower() not in masked


@pytest.mark.parametrize("text", ["B-17, Green Park Extension", "4B rose villa", "21/4 kalidas street", "indiranagar 2nd stage"])
def test_other_ways_to_write_an_address_are_masked(text):
    assert set(mask(text, {"customer": {"name": "A"}, "address": {"line1": "x"}}).replace(",", " ").split()) == {"[ADDRESS]"}


@pytest.mark.parametrize("text", ["kal 5-6 baje aana", "come at 5pm on 24 dec", "2nd time you failed"])
def test_days_and_times_are_not_masked(text):
    assert mask(text, {"customer": {"name": "A"}, "address": {"line1": "x"}}) == text
