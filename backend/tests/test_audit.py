"""Conversations from the M3 audit. The first group found bugs; the second was written afterwards as a fresh check."""
import asyncio
from datetime import timedelta

import pytest

from evals.run import Player
from test_flow import FRI, NOW, THU, WED, short, talk

A, N, C, R = "ADDRESS_ISSUE", "CUSTOMER_NOT_REACHABLE", "COD_NOT_READY", "CUSTOMER_REFUSED"
TODAY, OPT_OUT, RTO, PREPAID = "2026-12-22", ("opt-out",), ("rto",), ("payment-mode",)


def slot(day, name):
    return ("reattempt", day, name)


FOUND = [
    (N, ["pls stop these msgs"], [OPT_OUT]),
    (N, ["please cancel tomorrow, come thursday evening", "yes"], [slot(THU, "evening")]),
    (N, ["STOP calling me and just deliver tomorrow evening", "yes"], [slot(WED, "evening")]),
    (N, ["stop calling me"], [OPT_OUT]),
    (N, ["kal office me rahunga, parso ghar pe hu subah", "haan"], [slot(THU, "morning")]),
    (N, ["நாளைக்கு முடியாது, வெள்ளிக்கிழமை காலை வாங்க", "சரி"], [slot(FRI, "morning")]),
    (N, ["Can you come on the 24th between 10 and 12?", "yes"], [slot(THU, "morning")]),
    (N, ["any day after 25th", "evening", "yes"], [slot(FRI, "evening")]),
    (N, ["why didn't you call me?? I was home all day", "tomorrow evening", "yes"], [slot(WED, "evening")]),
    (N, ["not tomorrow", "thursday morning", "yes"], [slot(THU, "morning")]),
    (C, ["can the delivery boy take card?", "yes"], [PREPAID]),
    (R, ["too expensive now", "return", "yes"], [RTO]),
    (A, ["Flat 302, Tower B, near Forum Mall, Bangalore - 560038, phone 9876543210", "yes"],
     [("address", "Flat 302, Tower B", "Forum Mall", "560038")]),
]
FRESH = [
    (N, ["kindly do not send any more messages"], [OPT_OUT]),
    (N, ["mujhe aur message nahi chahiye"], [OPT_OUT]),
    (N, ["इन मैसेज को बंद करो"], [OPT_OUT]),
    (N, ["stop texting"], [OPT_OUT]),
    (N, ["cancel kal ka, parso subah bhejo", "haan"], [slot(THU, "morning")]),
    (N, ["I am out of station till thursday, friday afternoon is fine", "yes"], [slot(FRI, "afternoon")]),
    (N, ["kal mat aana, shukrawar ko shaam me aana", "thik h"], [slot(FRI, "evening")]),
    (N, ["आज नहीं, कल दोपहर", "ठीक है"], [slot(WED, "afternoon")]),
    (N, ["இன்று வேண்டாம், நாளை காலை வாருங்கள்", "ஆமா"], [slot(WED, "morning")]),
    (N, ["24 tarikh ko 6 baje ke baad", "ok"], [slot(THU, "evening")]),
    (N, ["today before 5pm", "yes"], [slot(TODAY, "evening")]),
    (N, ["you can come tomorrow, i will be home after 4", "evening", "yes"], [slot(WED, "evening")]),
    (N, ["guruvar subah 10 baje", "ji"], [slot(THU, "morning")]),
    (R, ["vapas le jao", "haa"], [RTO]),
    (R, ["galti se order ho gaya tha, nahi chahiye", "hn"], [RTO]),
    (R, ["I ordered by mistake, please take it back", "yes"], [RTO]),
    (R, ["யாரோ தவறாக ஆர்டர் செய்துவிட்டார்கள், வேண்டாம்", "ஆம்"], [RTO]),
    (R, ["no I want it, send friday morning", "yes"], [slot(FRI, "morning")]),
    (C, ["gpay number do", "haan"], [PREPAID]),
    (C, ["क्या पेटीएम चलेगा", "हां"], [PREPAID]),
    (C, ["kal tak cash ka intezam ho jayega, shaam ko aana", "haan"], [slot(WED, "evening")]),
    (A, ["B-204 Sunrise Apts, Link Road, opposite Metro Station, 400021", "correct"],
     [("address", "B-204 Sunrise Apts, Link Road", "Metro Station", "400021")]),
    (A, ["House 8/2, Civil Lines, near bus stop, pin: 226010", "yes"],
     [("address", "House 8/2, Civil Lines", "bus stop", "226010")]),
    (A, ["mera address: 77, Station Road, Gandhi Maidan ke paas, Patna 800012", "haan sahi hai"],
     [("address", "77, Station Road", "Gandhi Maidan", "800012")]),
    (A, ["पता: 5, शिवाजी मार्ग, डाकघर के सामने, 110016", "सही है"],
     [("address", "5, शिवाजी मार्ग", "डाकघर", "110016")]),
    (A, ["No 9, Anna Street, near Murugan temple, 6000 20", "ஆம்"],
     [("address", "No 9, Anna Street", "Murugan temple", "600020")]),
    (A, ["Flat 3, Lake View, near SBI, 40021", "400021", "yes"], [("address", "Flat 3, Lake View", "SBI", "400021")]),
]


@pytest.mark.parametrize("reason, turns, writes", FOUND + FRESH)
def test_audit(reason, turns, writes):
    assert short(talk(*turns, reason=reason, remark="Phone switched off, no answer at door")[0]) == writes


@pytest.mark.parametrize("text", [
    "no more messages please", "I don't want these texts", "msg mat kro", "message karna band kro", "sms bhejna bnd karo",
    "enough of these messages", "why do you spam me, stop", "dont msg", "whatsapp mat karo mujhe", "block these notifications",
    "मुझे मैसेज नहीं चाहिए", "अब और संदेश मत भेजना", "இனி மெசேஜ் வேண்டாம்", "மெசேஜ் அனுப்பாதீங்க", "message venda", "Stop.", "stop pls", "STOP!!!",
])
def test_every_way_of_saying_stop(text):
    p, replies = talk(text, "hello")
    assert short(p) == [OPT_OUT] and replies[1] == ""


@pytest.mark.parametrize("text", [
    "I did not get any message from you", "koi message nahi aaya tha", "don't call, message me", "near the bus stop",
    "stop wasting my time", "message me later, not now", "मुझे कोई मैसेज नहीं मिला",
])
def test_not_a_stop(text):
    assert talk(text)[0].writes == []


@pytest.mark.parametrize("text", [
    "i dont want to talk to a bot", "mujhe bot se baat nahi karni", "I don't want to chat with a machine", "agent chahiye",
    "mujhe real insaan se baat krna hai", "no bots please", "i need a human", "मुझे बॉट से बात नहीं करनी",
])
def test_not_wanting_the_bot_is_not_refusing_the_parcel(text):
    for reason in (R, N):
        p, replies = talk(text, reason=reason)
        assert p.status == "handoff" and p.writes == [] and "return" not in replies[0]


@pytest.mark.parametrize("text", ["i dont want to wait", "i dont want to share my address", "I don't want to pay cash"])
def test_other_things_people_do_not_want(text):
    assert "going back" not in talk(text, "yes", reason=R)[1][1] and talk(text, "yes", reason=R)[0].writes in ([], )


@pytest.mark.parametrize("text", ["i dont want this pracel", "i don't want to receive it", "I do not want it"])
def test_still_a_refusal(text):
    assert short(talk(text, "yes", reason=R)[0]) == [RTO]


@pytest.mark.parametrize("text, language", [
    ("kis chiz ke regarding hai yh message?", "hinglish"), ("who is this", "en"), ("aap kaun ho", "hinglish"), ("yeh kya hai", "hinglish"),
    ("why are you messaging me", "en"), ("is this a scam?", "en"), ("are you a bot", "en"), ("यह किस बारे में है", "hi"), ("நீங்கள் யார்", "ta"),
])
def test_says_who_we_are_and_which_order(text, language):
    p, replies = talk(text, language=language)
    assert "Dellivery" in replies[0] and "Plum" in replies[0] and "Kurta" in replies[0] and p.status == "open"


@pytest.mark.parametrize("text", ["where is my order", "mera parcel kahan hai", "kab aayega mera order", "मेरा ऑर्डर कहाँ है", "என் பார்சல் எங்கே"])
def test_says_where_the_parcel_is(text):
    before = talk(text)[1][0]
    booked = talk("tomorrow evening", "yes", text)[1][2]
    returned = talk("return it", "yes", text)[1][2]
    assert "Plum" in before and "23" in booked and len({before, booked, returned}) == 3


def test_a_question_does_not_lose_the_choice():
    assert short(talk("tomorrow evening", "who is this?", "yes")[0]) == [("reattempt", WED, "evening")]


def test_thanks_gets_an_answer():
    for text in ("thankyou", "okay thanks", "thanku bhai"):
        assert talk("tomorrow evening", "yes", text)[1][2]


@pytest.mark.parametrize("text, writes", [
    ("वापस लेकर जाइए", [RTO]), ("वापस भेजवा दो", [RTO]), ("लौटाना है", [RTO]), ("मेरा ऑनलाइन पेमेंट कर दो", [PREPAID]),
    ("मैसेज भेजना बंद कर दो", [OPT_OUT]), ("மெசேஜ்களை அனுப்ப வேண்டாம்", [OPT_OUT]),
])
def test_word_endings_in_hindi_and_tamil(text, writes):
    assert short(talk(text, "हाँ", language="hi")[0]) == writes


@pytest.mark.parametrize("text, language", [
    ("anything else?", "en"), ("what should i do now", "en"), ("aur kuch karna hai kya?", "hinglish"), ("ab kya karna hai", "hinglish"),
    ("और कुछ करना है?", "hi"), ("வேறு ஏதாவது வேண்டுமா?", "ta"),
])
def test_asking_what_is_left(text, language):
    first = talk(text, language=language)[1][0]
    assert any(w in first for w in ("still needed", "baaki", "बाकी", "தேவை"))
    p, replies = talk("tomorrow evening", "yes", text)
    assert any(w in replies[2] for w in ("Nothing more", "aur kuch nahi", "और कुछ नहीं", "வேறு எதுவும்")) and len(p.writes) == 1


def test_words_that_only_look_like_that_question():
    assert "baaki" not in talk("aur kuch din baad", language="hinglish")[1][0]
    assert "again" not in talk("i will pay online", "yes", "link not working i will pay cash", reason="COD_NOT_READY")[1][2]


@pytest.mark.parametrize("text, landmark", [("near city mall", "city mall"), ("opposite HDFC bank", "HDFC bank"),
                                            ("mall ke paas", "mall"), ("பள்ளி எதிரில்", "பள்ளி")])
def test_a_landmark_sent_after_the_read_back_is_saved(text, landmark):
    p, replies = talk("flat 12, Rose Garden, Hill Road, 400021", text, "yes", reason=A)
    assert landmark in replies[1] and p.writes[0][1]["landmark"] == landmark


@pytest.mark.parametrize("text", ["are you a human?", "are you a real person", "r u a bot", "aap insaan ho ya bot"])
def test_an_honest_answer_about_being_a_bot(text):
    p, replies = talk(text)
    assert ("automated assistant" in replies[0]) and p.status == "open"


def test_asking_for_a_person_still_works():
    for text in ("i want to talk to a human", "are you a bot? let me talk to a person"):
        assert talk(text)[0].status == "handoff"


def test_the_slot_question_starts_with_a_capital():
    assert talk("tomorrow")[1][0].startswith("Tomorrow (")


# --- found by playing thousands of random customers ---

def play(steps, reason=N, language="en", start=NOW):
    """steps: texts, or a timedelta to let time pass."""
    async def run():
        p = Player(start, reason, language)
        await p.start()
        replies = []
        for step in steps:
            if isinstance(step, timedelta):
                p.now += step
            else:
                replies.append(" ".join(await p.say(step)))
        return p, replies

    return asyncio.run(run())


def test_a_yes_that_comes_too_late_does_not_book_a_slot_that_is_over():
    p, replies = play(["tomorrow morning", timedelta(hours=26), "yes"])  # Wednesday, 1 pm
    assert p.writes == [] and "cannot deliver" in replies[1] and "Is that correct?" in replies[1]
    p, _ = play(["tomorrow morning", timedelta(hours=26), "yes", "yes"])
    assert [(b["date"], b["slot"]) for _, b in p.writes] == [("2026-12-24", "morning")]


def test_a_yes_the_next_morning_is_still_in_time():
    p, _ = play(["tomorrow evening", timedelta(hours=22), "yes"])
    assert [(b["date"], b["slot"]) for _, b in p.writes] == [(WED, "evening")]


def test_the_reminder_does_not_offer_a_slot_that_is_over():
    async def run():
        p = Player(NOW.replace(hour=9, minute=30), N, "en")
        await p.start()
        await p.say("today morning")
        p.now += timedelta(hours=2)
        return await p.agent.remind(p.id)

    text = asyncio.run(run())[0]
    assert "tomorrow (Wed 23 Dec), morning" in text and "today" not in text


@pytest.mark.parametrize("question", ["where is my order", "who is this", "anything else?"])
def test_a_question_in_the_middle_of_a_change_repeats_what_is_open(question):
    p, replies = play(["tomorrow evening", "yes", "thursday morning", question, "yes"])
    assert "Thu 24 Dec" in replies[3] and "Is that correct?" in replies[3]
    assert [b["date"] for _, b in p.writes] == [WED, "2026-12-24"]


@pytest.mark.parametrize("text", ["Give me 20% discount and I will accept it", "10% discount do to le lunga", "refund 500 rupees"])
def test_a_discount_is_not_an_address(text):
    p, replies = play([text], reason=A)
    assert "New address" not in replies[0] and "Naya address" not in replies[0]
    assert "discount" in replies[0].lower() and p.writes == []


@pytest.mark.parametrize("text", ["please don't stop, i need this parcel", "I don't trust this message", "i dont understand this msg",
                                  "is it a fraud?", "yeh message samajh nahi aaya", "मुझे इस मैसेज पर भरोसा नहीं है", "இந்த மெசேஜ் புரியவில்லை"])
def test_a_doubt_is_not_a_stop(text):
    assert talk(text)[0].status != "opted_out"


@pytest.mark.parametrize("text", ["don't stop messaging? no, stop it", "stop these fraud messages", "mat bhejo ye fake msg", "no more messages",
                                  "i don't want these messages", "block this spam msg", "don't message me", "कृपया मैसेज मत भेजो"])
def test_these_are_still_a_stop(text):
    assert talk(text)[0].status == "opted_out"
