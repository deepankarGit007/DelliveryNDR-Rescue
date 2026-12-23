import asyncio
import json
import re

import pytest

from app.agent.replies import LANGUAGES, TEXT, TONES
from app.brands import Brands
from evals.run import Player
from test_flow import NOW, short

STRICT = "Sitara Demo"


def talk(*turns, brand=STRICT, reason="CUSTOMER_NOT_REACHABLE", language="en"):
    async def run():
        p = Player(NOW, reason, language, brand=brand)
        replies = [await p.start()] + [await p.say(t) for t in turns]
        return p, [" ".join(r) for r in replies]

    return asyncio.run(run())


def status(p):
    return p.agent.store.load(p.id).status


def test_every_real_brand_lets_the_bot_do_everything():
    brands = Brands.load()
    for name in ("The Souled Store", "Bombay Shaving Co", "boAt", "Lenskart Lite", "Sugar Cosmetics", "Snitch", "Wakefit",
                 "Bewakoof", "Plum", "Mamaearth", "A brand nobody listed"):
        assert len(brands.of(name).actions) == 4 and len(brands.of(name).languages) == 4
    assert brands.of(" sugar  COSMETICS ").tone == "warm"


@pytest.mark.parametrize("data", [
    {"brands": {"X": {"tone": "funny"}}}, {"brands": {"X": {"actions": ["rto"]}}}, {"brands": {"X": {"languages": []}}},
    {"brands": {"X": {"langauges": ["en"]}}}, {"brand": {}},
])
def test_a_mistake_in_the_file_stops_the_app(data):
    with pytest.raises(ValueError):
        Brands(data)


@pytest.mark.parametrize("text, reason", [
    ("i dont want it", "CUSTOMER_REFUSED"), ("no", "CUSTOMER_REFUSED"), ("I never ordered this", "CUSTOMER_NOT_REACHABLE"),
    ("can i pay online", "COD_NOT_READY"), ("return kar do", "COD_NOT_READY"),
])
def test_what_the_brand_does_not_allow_goes_to_the_desk(text, reason):
    p, replies = talk(text, "yes", reason=reason)
    assert "support team" in replies[1] and replies[2] == "" and p.writes == [] and status(p) == "handoff"


def test_the_bot_does_not_offer_what_it_may_not_do():
    assert "return" not in talk(reason="CUSTOMER_REFUSED")[1][0]
    assert "online" not in talk(reason="COD_NOT_READY")[1][0]
    reply = talk("give me a discount")[1][1]
    assert "cannot offer discounts" in reply and "return" not in reply


def test_allowed_actions_and_stop_still_work():
    assert short(talk("tomorrow evening", "yes", reason="CUSTOMER_REFUSED")[0])[0][0] == "reattempt"
    assert short(talk("yes", "tomorrow evening", "yes", reason="CUSTOMER_REFUSED")[0])[0][0] == "reattempt"
    p, _ = talk("STOP")
    assert short(p)[0][0] == "opt-out" and status(p) == "opted_out"


def test_a_changed_rule_is_checked_again_before_saving():
    async def run():
        p = Player(NOW, "CUSTOMER_REFUSED", "en", brand="Plum")
        await p.start()
        await p.say("return it")
        p.agent.brands = Brands({"brands": {"Plum": {"actions": ["reattempt"]}}})
        await p.say("yes")
        return p

    p = asyncio.run(run())
    assert p.writes == [] and status(p) == "handoff"


@pytest.mark.parametrize("language, text, expected", [
    ("ta", "நாளை மாலை", "en"), ("hi", "कल शाम", "hinglish"), ("hinglish", "kal shaam ko bhej do", "hinglish")])
def test_only_the_brands_languages_are_used(language, text, expected):
    p, replies = talk(text, language=language)
    assert p.agent.store.load(p.id).language == expected
    assert not re.search(r"[\u0900-\u097f\u0b80-\u0bff]", " ".join(replies))


@pytest.mark.parametrize("brand, words", [("Mamaearth", ("Hi there", "All set", "Happy to help")),
                                          ("Lenskart Lite", ("Good day", "is confirmed", "Thank you for your time")),
                                          ("Plum", ("Hi! This", "Done.", "You're welcome"))])
def test_each_tone(brand, words):
    _, replies = talk("tomorrow evening", "yes", "thanks", brand=brand)
    for word, reply in zip(words, (replies[0], replies[2], replies[3])):
        assert word in reply


def test_every_tone_keeps_the_details_in_all_languages():
    fields = lambda text: sorted(re.findall(r"{(\w+)}", text))
    for texts in TONES.values():
        for name, by_language in texts.items():
            assert set(by_language) == set(LANGUAGES)
            for language, text in by_language.items():
                assert fields(text) == fields(TEXT[name][language])


def test_the_settings_file_only_lists_differences():
    assert all(own for own in json.loads(Brands.load.__func__.__defaults__[0].read_text())["brands"].values())
