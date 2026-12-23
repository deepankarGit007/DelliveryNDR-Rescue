"""What the bot may do for each brand. Edit `brands.json`; a mistake in it stops the app at startup.

Limits apply to the bot only: what a brand does not allow goes to the desk.
STOP, the read-back and the ban on promising money are not settings.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FILE = Path(__file__).with_name("brands.json")
Action = Literal["reattempt", "address", "prepaid", "rto"]
Language = Literal["en", "hinglish", "hi", "ta"]
# What to use when a customer's language is not allowed: the closest one first.
NEXT_BEST = {"hi": ("hinglish", "en"), "hinglish": ("hi", "en"), "ta": ("en",), "en": ()}


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tone: Literal["standard", "warm", "formal"] = "standard"
    actions: tuple[Action, ...] = ("reattempt", "address", "prepaid", "rto")
    languages: tuple[Language, ...] = Field(default=("en", "hinglish", "hi", "ta"), min_length=1)

    @field_validator("actions")
    @classmethod
    def can_book(cls, actions: tuple[str, ...]) -> tuple[str, ...]:
        if "reattempt" not in actions:
            raise ValueError("every brand must allow \"reattempt\"; without it the bot has nothing to offer")
        return actions

    def language(self, wanted: str) -> str:
        return next((x for x in (wanted, *NEXT_BEST[wanted]) if x in self.languages), self.languages[0])


class Brands:
    def __init__(self, data: dict):
        if unknown := set(data) - {"default", "brands"}:
            raise ValueError(f"brands.json: unknown section {sorted(unknown)}")
        default = data.get("default", {})
        self._default = Rules(**default)
        # A brand states only what differs from the default.
        self._rules = {_key(name): Rules(**{**default, **own}) for name, own in data.get("brands", {}).items()}

    @classmethod
    def load(cls, path: Path = FILE) -> "Brands":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def of(self, brand: str) -> Rules:
        return self._rules.get(_key(brand), self._default)


def _key(brand: str) -> str:
    return " ".join(brand.lower().split())
