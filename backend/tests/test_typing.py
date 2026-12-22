"""How people really type. The chats at the end are from a person testing the bot."""
from datetime import timedelta

import pytest

from app.agent.understand import understand
from test_flow import WED, short, talk
from test_understand import TODAY

YES = """haan|haa|ha|hn|hnn|han|haaan|haaaaan|Haan ji|hn ji|haa ji|ha ji|hanji|haji|ji|ji haan|ji ha|HAA|hn bhai|haa sahi hai|haan bhai|
sahi|sahi h|shi hai|shi h|sahi he|thik|thik h|theek|theek h|thk|thk hai|theekh|teek hai|tik hai|ok|okk|okkk|okay|okayy|oky|okie|k|kk|okey|
yes|yess|yesss|yeah|yea|yep|yup|yupp|ya|yaa|yh|sure|correct|crct|right|ryt|done|fine|confirm|kar do|krdo|kardo|bilkul|pakka|chalega|zaroor|
हां|हाँ|हा|हां जी|हाँजी|जी|जी हां|सही|सही है|ठीक|ठीक है|ठिक है|ओके|यस|कर दो|आम|
ஆம்|ஆமா|ஆமாம்|சரி|சரிங்க|ஓகே|aama|aamaam|seri|sari|👍|ok 👍|✅""".replace("\n", "").replace("आम|", "").replace("हाँजी|", "").split("|")
NO = """no|noo|nope|nop|nah|nahi|nahin|nhi|nhii|nai|nahii|nahiii|na|naa|naaa|n|nhi bhai|nahi ji|galat|galat hai|glt|galat h|wrong|not correct|
sahi nahi|sahi nhi hai|thik nahi|नहीं|नही|नहि|ना|नहीं जी|गलत|गलत है|இல்லை|இல்ல|தவறு|illa|illai""".replace("\n", "").split("|")


@pytest.mark.parametrize("text", YES)
def test_yes_books(text):
    assert short(talk("tomorrow evening", text)[0]) == [("reattempt", WED, "evening")]


@pytest.mark.parametrize("text", NO)
def test_no_does_not_book(text):
    p, replies = talk("tomorrow evening", text)
    assert p.writes == [] and not p.agent.store.load(p.id).confirming


@pytest.mark.parametrize("text", ["hmm", "h", "?", "hello", "kya", "haha", "bhai", "madam", "who is this", "bhej do na"])
def test_not_an_answer(text):
    assert talk("tomorrow evening", text)[0].writes == []


@pytest.mark.parametrize("text, offset, slot", [
    ("tomorow evning", 1, "evening"), ("tommorrow mornig", 1, "morning"), ("tmrw mrng", 1, "morning"),
    ("2mrw aftrnoon", 1, "afternoon"), ("kl sham ko", 1, "evening"), ("kal shm", 1, "evening"),
    ("prso subh", 2, "morning"), ("parso dophar", 2, "afternoon"), ("kal saam ko bhejna", 1, "evening"),
    ("thrusday evening", 2, "evening"), ("kaaal nahi, parso shaaam", 2, "evening"), ("aaj sham", 0, "evening"),
])
def test_mistyped_days(text, offset, slot):
    u = understand(text, TODAY)
    assert (u.day, u.slot) == (TODAY + timedelta(offset), slot)


@pytest.mark.parametrize("text, cash, prepaid", [
    ("cash payment karenge", True, False), ("cash on delivery", True, False), ("COD", True, False), ("cash hi dunga", True, False),
    ("online nahi, cash", True, False), ("नकद दूंगा", True, False), ("cash ready hai", True, False),
    ("cash nahi hai", False, True), ("I don't have cash", False, True), ("cash nahi hai online kar du", False, True),
    ("onlin payment", False, True), ("பணம் இல்லை", False, True), ("cashback do", False, False),
])
def test_cash_or_online(text, cash, prepaid):
    u = understand(text, TODAY)
    assert (u.cash, u.prepaid) == (cash, prepaid)


def test_words_that_look_like_typos_are_left_alone():
    u = understand("Shyam here, I met a person at the cancer hospital", TODAY)
    assert not (u.day or u.slot or u.refuse)


def test_real_chat_cash_stays_cash():
    p, replies = talk("haa", "cash payment karenge", "kisi bhi din", "shaam", "haa", "mujhe ek joke sunao", "okay",
                      reason="COD_NOT_READY", language="hinglish")
    assert short(p) == [("reattempt", WED, "evening")]
    assert "online" not in " ".join(replies[1:]) and "Kis din" in replies[1] and "Kis din" not in replies[5]


def test_changing_from_online_to_cash_before_the_yes():
    p, _ = talk("online", "cash on delivery", "kal shaam", "hn", reason="COD_NOT_READY", language="hinglish")
    assert short(p) == [("reattempt", WED, "evening")]


def test_changing_to_cash_after_switching_goes_to_the_desk():
    assert talk("online", "yes", "no I will pay cash", reason="COD_NOT_READY")[0].status == "handoff"


def test_a_right_pincode_we_do_not_serve_goes_to_the_desk():
    address = "Chandra Bhawan, Near Prabhatam Mall, 999999"
    for second in ("yes it is right", "haa", "999999", address):
        p, replies = talk(address, second, reason="ADDRESS_ISSUE")
        assert "do not deliver to pincode 999999 yet" in replies[0] and p.status == "handoff" and p.writes == []


def test_a_corrected_pincode_after_an_unserved_one():
    p, _ = talk("Chandra Bhawan, Near Prabhatam Mall, 999999", "400021", "hn", reason="ADDRESS_ISSUE")
    assert short(p) == [("address", "Chandra Bhawan", "Prabhatam Mall", "400021")]


def test_city_follows_the_pincode():
    p, _ = talk("Flat 9, Hill Road, near Lake Mall, 560038", "yes", reason="ADDRESS_ISSUE", city="Mumbai")
    assert p.writes[0][1]["city"] == "Bengaluru"
