"""Messages written for these tests; none are copied from the 300 samples."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.agent.understand import understand

TODAY = date(2026, 12, 22)  # a Tuesday
SAMPLES = Path(__file__).parent.parent / "evals/data/sample_conversations.jsonl"


@pytest.mark.parametrize("text, offset, slot", [
    ("can u come tmrw evening", 1, "evening"),
    ("Tomorrow is not possible, day after tomorrow morning", 2, "morning"),
    ("not tomorrow. thursday afternoon", 2, "afternoon"),
    ("deliver on 25th dec after 5 pm", 3, "evening"),
    ("24/12 morning pls", 2, "morning"),
    ("Dec 24, 11 am", 2, "morning"),
    ("in 2 days, between 2 and 5 pm", 2, "afternoon"),
    ("Good morning, please deliver tomorrow evening", 1, "evening"),
    ("today evening", 0, "evening"),
    ("sunday morning", 5, "morning"),
    ("any time tomorrow", 1, "any"),
    ("tomorrow", 1, None),
    ("evening works better", None, "evening"),
    ("tomorrow morning, sorry evening", 1, "evening"),
    ("next week", 7, None),
    ("bhaiya kal nahi, parso sham ko", 2, "evening"),
    ("kal main ghar pe nahi tha, aaj shaam ko bhej do", 0, "evening"),
    ("phone band tha kal subah bhej dena", 1, "morning"),
    ("kal 5 baje aa jana", 1, "evening"),
    ("guruwar ko dopahar me", 2, "afternoon"),
    ("do din baad subah", 2, "morning"),
    ("subah nahi, kal shaam ko", 1, "evening"),
    ("kal kabhi bhi", 1, "any"),
    ("कल नहीं परसों सुबह", 2, "morning"),
    ("कल मैं घर पर नहीं था, आज शाम भेज दीजिए", 0, "evening"),
    ("शुक्रवार दोपहर", 3, "afternoon"),
    ("कल 11 बजे", 1, "morning"),
    ("२४ दिसंबर को शाम", 2, "evening"),
    ("நாளைக்கு சாயந்தரம் வாங்க", 1, "evening"),
    ("நாளை வேண்டாம், நாளை மறுநாள் காலை", 2, "morning"),
    ("வெள்ளிக்கிழமை மாலை", 3, "evening"),
    ("naalaiku maalai vaanga", 1, "evening"),
])
def test_day_and_slot(text, offset, slot):
    u = understand(text, TODAY)
    assert (u.day, u.slot) == (None if offset is None else TODAY + timedelta(offset), slot)
    assert not (u.refuse or u.stop or u.abuse or u.address)


@pytest.mark.parametrize("text, language", [
    ("please come later", "en"), ("mujhe parcel chahiye", "hinglish"), ("मुझे चाहिए", "hi"),
    ("எனக்கு வேண்டும்", "ta"), ("naalaiku vaanga", "ta"), ("ok", None), ("STOP", None),
])
def test_language(text, language):
    assert understand(text, TODAY).language == language


@pytest.mark.parametrize("text, flag", [
    ("Stop", "stop"), ("please stop messaging me", "stop"), ("don't message me again", "stop"),
    ("mujhe message mat karo", "stop"), ("मैसेज भेजना बंद करो", "stop"), ("unsubscribe", "stop"),
    ("செய்தி அனுப்ப வேண்டாம்", "stop"),
    ("what a stupid company", "abuse"), ("bakwas service hai tumhari", "abuse"), ("घटिया लोग", "abuse"),
    ("thoda paise kam karo", "money"), ("will you give me 10% off", "money"), ("कुछ कम करो दाम कम", "money"),
    ("mujhe refund chahiye", "money"), ("விலை குறைத்து தருவீர்களா", "money"),
    ("I did not place this order", "refuse"), ("order nahi kiya maine", "refuse"), ("please return the parcel", "refuse"),
    ("mujhe nahi chahiye", "refuse"), ("मुझे नहीं चाहिए", "refuse"), ("எனக்கு வேண்டாம்", "refuse"),
    ("can i do gpay", "prepaid"), ("phonepe se kar dunga", "prepaid"), ("यूपीआई से दे दूँ?", "prepaid"),
    ("ஜிபே பண்ணலாமா", "prepaid"),
    ("i want to talk to a human", "human"), ("parcel mil gaya", "received"),
    ("ha bhai", "yes"), ("yep thats right", "yes"), ("no problem", "yes"), ("👍", "yes"), ("ठीक है", "yes"), ("ஆமா", "yes"),
    ("nope", "no"), ("sahi nahi hai", "no"), ("not correct", "no"), ("गलत है", "no"), ("இல்லை", "no"),
    ("my brother ordered it, I want it", "wants"), ("don't cancel, I want it", "wants"), ("cancel mat karo bhai", "wants"),
])
def test_intent(text, flag):
    assert getattr(understand(text, TODAY), flag)


@pytest.mark.parametrize("text, flag", [
    ("stop wasting my time", "stop"), ("near the bus stop", "stop"), ("don't cancel, I want it", "refuse"),
    ("cancel mat karo bhai", "refuse"), ("I don't want it tomorrow, come thursday morning", "refuse"),
    ("online nahi kar sakta", "prepaid"), ("House no 5, Bewakoof Street", "abuse"), ("no problem", "no"),
    ("Bewakoof ka parcel kal bhej do", "abuse"),
])
def test_not_mistaken(text, flag):
    assert not getattr(understand(text, TODAY), flag)


@pytest.mark.parametrize("text, line1, landmark, pincode", [
    ("Flat 12B, Rose Villa, MG Road, opposite City Mall, 560001", "Flat 12B, Rose Villa, MG Road", "City Mall", "560001"),
    ("my address is 45 Park Street, behind Axis Bank, pin 560 001", "45 Park Street", "Axis Bank", "560001"),
    ("Morning Glory Apartments Flat 9, near Eden School 560001", "Morning Glory Apartments Flat 9", "Eden School", "560001"),
    ("Makaan 7, Gali 3, Shastri Nagar, mandir ke saamne, 110016", "Makaan 7, Gali 3, Shastri Nagar", "mandir", "110016"),
    ("landmark is HDFC Bank", None, "HDFC Bank", None),
    ("pincode is 5600", None, None, "5600"),
    ("मकान 21, गांधी नगर, स्कूल के पास, पिन कोड ११००१६", "मकान 21, गांधी नगर", "स्कूल", "110016"),
    ("வீட்டு எண் 4, காந்தி தெரு, கோயில் அருகில், 600020", "வீட்டு எண் 4, காந்தி தெரு", "கோயில்", "600020"),
])
def test_address(text, line1, landmark, pincode):
    a = understand(text, TODAY, "Bengaluru", "address").address
    assert (a.line1, a.landmark, a.pincode) == (line1, landmark, pincode)


def test_day_and_address_in_one_message():
    u = understand("Flat 5, Hill Road, near Lake Mall, 400021. Come tomorrow evening", TODAY, "Mumbai", "address")
    assert (u.address.line1, u.address.landmark, u.address.pincode) == ("Flat 5, Hill Road", "Lake Mall", "400021")
    assert (u.day, u.slot) == (TODAY + timedelta(1), "evening")


def test_every_sample_shows_its_language():
    for line in SAMPLES.read_text().splitlines():
        row = json.loads(line)
        for text in row["customer_turns"]:
            assert understand(text, TODAY).language in (row["language"], None), text
