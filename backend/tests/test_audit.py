"""Conversations from the M3 audit. The first group found bugs; the second was written afterwards as a fresh check."""
import pytest

from test_flow import FRI, THU, WED, short, talk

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
