"""Remove personal details from a customer message before it goes to an AI provider."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from .agent.understand import DIGITS, HOUSE, LANDMARK_AFTER, LANDMARK_BEFORE

EMAIL_OR_UPI = re.compile(r"\S+@\S+")
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
LONG_NUMBER = re.compile(r"\d{4,}|\d{3} \d{3}")
NAME_WORD = r"[^\s,.!?।]+"
SAYS_NAME = re.compile(
    rf"(\bmy name is|\bname\s*:|\bmera na?am|\ben peyar|\bmain(?= {NAME_WORD} (?:bol|hoon|hu\b))|मेरा नाम|मैं(?= {NAME_WORD} (?:बोल|हूँ|हूं))|என் பெயர்)"
    rf"\s+({NAME_WORD}(?-i: [A-Z][a-z]+)?)", re.I)

# Only before a capital letter: "this is wrong" is not a name.
THIS_IS = re.compile(r"\b([Tt]his is|I am|I'm) ([A-Z][a-z]+)")


def mask(text: str, ndr: dict[str, Any]) -> str:
    """Replaces what we know about the customer, then anything that looks personal.

    It cannot catch everything, such as a number spelled out in words.
    """
    text = unicodedata.normalize("NFC", text).translate(DIGITS)
    text = LINK.sub("[LINK]", EMAIL_OR_UPI.sub("[ID]", text))
    text = PHONE.sub("[PHONE]", text)
    text = LONG_NUMBER.sub("[NUMBER]", text)
    text = THIS_IS.sub(r"\1 [NAME]", SAYS_NAME.sub(r"\1 [NAME]", text))
    known = [(n, "[NAME]") for n in ndr["customer"]["name"].split()]
    known += [(p.strip(), "[ADDRESS]") for p in ndr["address"]["line1"].split(",")]
    for value, label in known:
        if len(value) >= 3:
            text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", label, text, flags=re.I)
    text = LANDMARK_BEFORE.sub(lambda m: m[0].replace(m[1], "[ADDRESS]"), text)
    pieces = re.split(r"([,.;।\n])", text)
    return "".join("[ADDRESS]" if _is_place(p) else p for p in pieces)


def _is_place(piece: str) -> bool:
    return bool(LANDMARK_AFTER.search(piece)
                or (HOUSE.search(piece) and re.search(r"\d|[A-Z][a-z]+ [A-Z]", piece)))
