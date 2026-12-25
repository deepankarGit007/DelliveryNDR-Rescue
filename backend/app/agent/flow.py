"""The conversation: ask, read the choice back, wait for a yes, then write to the TMS.

The customer's choices collect in `conversation.draft`:
    rto (reason), address, prepaid, day (ISO date), slot
"""
from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from ..brands import Brands, Rules
from ..ledger import WriteLedger
from ..llm import LLM
from ..privacy import mask
from ..store import Conversation, Store
from ..tms import NDR, TMSClient, TMSMismatch, TMSRejected, TMSUnavailable
from ..tms.client import IST
from .replies import LANGUAGES, day_text, say, slot_text
from .slots import nearest, open_days, open_slots
from .understand import Understanding, understand

NOTE = "Chosen by the customer on chat"
TAMIL_CITIES = {"chennai", "coimbatore"}
HINDI_BELT = {"delhi", "lucknow", "patna", "jaipur"}
# First three digits of the pilot cities' pincodes.
CITY_OF_PINCODE = {"110": "Delhi", "226": "Lucknow", "302": "Jaipur", "400": "Mumbai", "411": "Pune", "500": "Hyderabad",
                   "560": "Bengaluru", "600": "Chennai", "641": "Coimbatore", "800": "Patna"}
MAX_UNCLEAR = 3
MAX_LLM_CALLS_A_DAY = 1000  # about ₹5; the chat page is public
MAX_BAD_PINCODES = 3


def first_language(ndr: NDR) -> str:
    preferred = (ndr.customer.preferred_language or "").lower()
    if preferred in LANGUAGES:
        return preferred
    city = ndr.address.city.lower()
    return "ta" if city in TAMIL_CITIES else "hinglish" if city in HINDI_BELT else "en"


class DeskError(Exception):
    """Something the desk may not do. The text is shown to them."""


class Agent:
    def __init__(self, store: Store, ledger: WriteLedger,
                 now: Callable[[], datetime] = lambda: datetime.now(IST), llm: Optional[LLM] = None,
                 brands: Optional[Brands] = None):
        self.brands = brands or Brands.load()
        self.store, self.ledger, self.now, self.llm = store, ledger, now, llm
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    # --- entry points; each returns the texts to send ---

    def start(self, ndr: NDR, source: str = "feed", account: str = "",
              opted_out: bool = False) -> tuple[Conversation, list[str]]:
        c = Conversation(ndr=ndr.model_dump(mode="json"), language=self.brands.of(ndr.brand).language(first_language(ndr)),
                         source=source, account=account)
        if opted_out or self.store.opted_out(c):
            c.status = "opted_out"
            self.store.save(c)
            return c, []
        self.store.save(c)
        self.store.add_event(c.awb_key, "NDR_RECEIVED", ndr.reason_code)
        c.asked = "address" if ndr.reason_code == "ADDRESS_ISSUE" else ""
        text = " ".join([self._say(c, "hello", brand=ndr.brand, item=ndr.items[0].name if ndr.items else ndr.awb),
                         self._opening(c), self._say(c, "stop_hint")])
        return c, self._send(c, [text], "CONTACTED")

    async def reply(self, conversation_id: str, text: str, tms: TMSClient) -> Optional[list[str]]:
        """None if there is no such conversation."""
        async with self._locks[conversation_id]:
            c = self.store.load(conversation_id)
            if c is None:
                return None
            self.store.add_message(c.id, "customer", text)
            self.store.add_event(c.awb_key, "CUSTOMER_REPLIED")
            if c.status == "opted_out":
                return []
            u = understand(text[:1000], self.now().date(), c.ndr["address"]["city"], c.asked)
            c.language = self._rules(c).language(u.language or c.language)
            if c.agent:
                # A person is answering. The bot still obeys STOP.
                return self._send(c, await self._opt_out(c, tms) if u.stop else [])
            if self.llm and self._puzzling(c, u, text) and self.store.llm_calls_today() < MAX_LLM_CALLS_A_DAY:
                await self._ask_llm(c, u, text)
            return self._send(c, await self._handle(c, u, text, tms))

    async def remind(self, conversation_id: str) -> list[str]:
        """Called when the customer stays silent: one reminder, then the desk takes over."""
        async with self._locks[conversation_id]:
            c = self.store.load(conversation_id)
            if c is None or not c.waiting or self.store.opted_out(c):
                return []
            if c.reminded:
                self._hand_off(c, "no reply")
                self.store.save(c)
                return []
            c.reminded = True
            question = (self._check_slot(c)[0] if c.confirming and self._slot_closed(c)
                        else self._read_back(c) if c.confirming
                        else self._ask_day(c) if c.status == "resolved" else self._opening(c))
            return self._send(c, [self._say(c, "reminder", brand=c.ndr["brand"]) + " " + question], "REMINDER_SENT")

    async def finish_pending(self, conversation_id: str, tms: TMSClient) -> None:
        """Try again to save a choice that the TMS had not confirmed."""
        async with self._locks[conversation_id]:
            c = self.store.load(conversation_id)
            if c is None:
                return
            awb = c.awb_key
            try:
                actions = await self.ledger.resume(tms, c.ndr_key)
            except TMSUnavailable:
                return  # stays pending for the next round
            except (TMSRejected, TMSMismatch, ValueError):
                self.store.add_event(awb, "TMS_REFUSED", "saved choice could not be applied; the desk must act")
                return
            if actions and c.draft and c.status == "handoff" and not c.agent:
                # We told the customer it was not saved yet. Save the rest of the choice and tell them.
                self._send(c, await self._write(c, tms))
                return
            for action in actions:
                self.store.add_event(awb, "TMS_" + action.upper(), "saved after a retry")
            actions = [a for a in actions if a != "opt_out"]  # not a result for the parcel
            c.done += actions
            c.resolved_at = c.resolved_at or (self.store.now() if actions else "")
            if c.status == "handoff" and actions and not c.agent:
                c.status = "resolved"
            self.store.save(c)

    # --- the desk ---

    async def take_over(self, conversation_id: str, who: str) -> None:
        """The bot goes silent until `hand_back`."""
        async with self._locks[conversation_id]:
            c = self._for_desk(conversation_id)
            if c.agent == who:
                return
            if c.agent:
                raise DeskError(f"{c.agent} is already handling this chat")
            c.agent, c.status, c.draft, c.confirming = who, "handoff", {}, False
            self.store.add_event(c.awb_key, "DESK_TOOK_OVER", who)
            self.store.save(c)

    async def hand_back(self, conversation_id: str, who: str) -> None:
        async with self._locks[conversation_id]:
            c = self._for_desk(conversation_id, who)
            c.agent, c.status, c.unclear = "", "resolved" if c.done else "open", 0
            c.asked = "address" if c.ndr["reason_code"] == "ADDRESS_ISSUE" and "address" not in c.done else ""
            if c.done and not {"reattempt", "rto"} & set(c.done):
                c.asked = "day"  # paid online or address fixed, but no delivery booked yet
            self.store.add_event(c.awb_key, "DESK_HANDED_BACK", who)
            # Say what is still open. Without this the customer would not know that we wait for them.
            self._send(c, self._join([self._say(c, "one_thing_left"), self._next_question(c)]) if c.waiting else [])

    async def close(self, conversation_id: str, who: str) -> None:
        async with self._locks[conversation_id]:
            c = self._for_desk(conversation_id, who)
            c.agent, c.status = "", "resolved" if c.done else "closed"
            c.asked = ""  # no reminder after the desk has finished
            self.store.add_event(c.awb_key, "DESK_CLOSED", who)
            self.store.save(c)

    async def desk_message(self, conversation_id: str, who: str, text: str) -> None:
        async with self._locks[conversation_id]:
            c = self._for_desk(conversation_id, who)
            if self.store.opted_out(c):
                raise DeskError("This customer said STOP and must not be messaged")
            self.store.add_message(c.id, "agent", text)
            self.store.add_event(c.awb_key, "DESK_REPLIED", who)
            self.store.save(c)

    async def desk_action(self, conversation_id: str, who: str, action: str, payload: dict, tms: TMSClient) -> None:
        """Save a change the desk agreed with the customer, and tell the customer."""
        async with self._locks[conversation_id]:
            c = self._for_desk(conversation_id, who)
            if action == "reattempt":
                day = date.fromisoformat(payload["day"])
                if payload["slot"] not in open_slots(day, self.now()):
                    raise DeskError("That time is not available. Pick a later one, not on a Sunday")
                c.draft = {"day": payload["day"], "slot": payload["slot"]}
            elif action == "address":
                problem = await self._pincode_problem(payload["pincode"], tms)
                if problem:
                    raise DeskError("The TMS does not deliver to this pincode" if problem == "unserved_pincode"
                                    else "This is not a valid pincode")
                city = CITY_OF_PINCODE.get(payload["pincode"][:3], c.ndr["address"]["city"])
                c.draft = {"address": {**payload, "city": city}}
            elif action == "prepaid":
                if c.outcome == "rto":
                    raise DeskError("This order is going back to the seller, so there is nothing to pay")
                c.draft = {"prepaid": True}
            else:
                c.draft = {"rto": "Agreed with the desk"}
            done_before = len(c.done)
            texts = await self._write(c, tms, by_desk=True)
            saved = len(c.done) > done_before
            c.draft, c.confirming, c.status = {}, False, "handoff"
            if saved and not self.store.opted_out(c):
                self._send(c, texts)
            self.store.add_event(c.awb_key, "DESK_CHANGED_DELIVERY" if saved else "DESK_CHANGE_FAILED", who)
            self.store.save(c)
            if not saved:
                raise DeskError("The TMS did not confirm this change. If it was not refused, we keep trying; "
                                "check the timeline before doing it again")

    def _for_desk(self, conversation_id: str, who: str = "") -> Conversation:
        c = self.store.load(conversation_id)
        if c is None:
            raise DeskError("This chat does not exist")
        if c.source == "eval":
            raise DeskError("Automated test chats are read-only")
        if c.status == "opted_out" and not who:
            raise DeskError("This customer said STOP and must not be messaged")
        if who and c.agent != who:
            raise DeskError("Take over the chat first")
        return c

    # --- the AI fallback ---

    @staticmethod
    def _puzzling(c: Conversation, u: Understanding, text: str) -> bool:
        """The rules found nothing, or only a stray "no" or "ok" in a longer sentence."""
        if u.clear or c.status in ("closed", "handoff"):
            return False
        return len(text.split()) > 3 if (u.yes or u.no) else len(text.strip()) > 1

    async def _ask_llm(self, c: Conversation, u: Understanding, text: str) -> None:
        """Adds the model's guess to `u`. The message is masked first."""
        asked = ("whether what the bot read back is correct" if c.confirming
                 else c.asked or f"what to do about the failed delivery ({c.ndr['reason_code']})")
        today = self.now().date()
        guess, usage = await self.llm.guess(mask(text[:500], c.ndr), asked, today)
        if usage:
            self.store.add_llm_call(c.id, usage.prompt_tokens, usage.completion_tokens, usage.rupees)
        if guess is None or guess.meaning == "unclear":
            return
        u.guessed, u.yes, u.no = True, guess.meaning == "agrees", guess.meaning == "disagrees"
        u.stop, u.abuse = guess.meaning == "stop_messages", guess.meaning == "abuse"
        u.money, u.human = guess.meaning == "discount_or_refund", guess.meaning == "wants_human"
        u.refuse, u.prepaid = guess.meaning == "return_order", guess.meaning == "pay_online"
        u.cash = guess.meaning == "pay_cash"
        u.wants, u.received = guess.meaning == "wants_delivery", guess.meaning == "already_received"
        u.asks_what, u.asks_where = guess.meaning == "asks_what", guess.meaning == "asks_where"
        u.asks_next, u.link_trouble = guess.meaning == "asks_next", guess.meaning == "link_trouble"
        u.address_wrong, u.undecided = guess.meaning == "address_wrong", guess.meaning == "undecided"
        if guess.meaning in ("reschedule", "wants_delivery", "pay_online", "pay_cash"):
            u.day = today + timedelta(days=guess.day_offset) if guess.day_offset >= 0 else None
            u.slot = None if guess.slot == "none" else guess.slot
            u.wants = u.wants or (guess.meaning == "reschedule" and not u.has_choice)

    # --- deciding ---

    async def _handle(self, c: Conversation, u: Understanding, text: str, tms: TMSClient) -> list[str]:
        if u.stop:
            return await self._opt_out(c, tms)

        new_choice = u.has_choice
        if c.status in ("closed", "handoff") and not new_choice:
            return []  # said goodbye, or the desk has it
        if u.human and not (u.day or u.slot or u.address):
            # Before "I don't want": they may not want the bot, not the parcel.
            return self._hand_off(c, "asked for a person", self._say(c, "handoff"))
        if u.received:
            return self._hand_off(c, "says it was delivered", self._say(c, "handoff"))

        if u.link_trouble and "prepaid" in c.done and c.outcome != "rto" and not (u.day or u.slot or u.address or u.cash):
            return await self._link_again(c, tms)

        blocked = self._not_allowed(c, u)
        if blocked:
            c.draft = {}
            said = [] if c.status == "handoff" else [self._say(c, "handoff")]  # the desk already has it
            return self._hand_off(c, f"{c.ndr['brand']} does not let the bot {blocked}", *said)

        if c.unserved and u.yes and not new_choice and not c.confirming:
            # The pincode is right and we do not go there. Asking again cannot help.
            return self._hand_off(c, f"pincode {c.unserved} not served", self._say(c, "handoff"))

        if c.confirming and not u.guessed:  # only the customer's own clear yes may write
            # "I never ordered it" again, after we asked: they insist, so do not ask a third time.
            insists = u.refuse and "rto" in c.draft
            if insists or (u.yes and not self._changes(c, u)):
                if self._slot_closed(c):  # the "yes" came hours later
                    return self._check_slot(c)
                return await self._write(c, tms)

        if u.cash and "prepaid" in c.done:
            return self._hand_off(c, "wants cash again after switching to online", self._say(c, "handoff"))
        if u.cash:
            c.draft.pop("prepaid", None)
            c.confirming = False
            if not new_choice and "day" not in c.draft:
                c.status = "open"
                c.draft.pop("rto", None)
                return [self._ask_day(c)]
        if u.refuse:
            c.draft = {"rto": "Customer says not ordered" if u.not_ordered else "Customer does not want it"}
            c.status = "open"
            return self._confirm(c)
        if new_choice:
            c.status, c.unclear = "open", 0
            c.draft.pop("rto", None)
            prefix = [self._say(c, "no_promise_short")] if u.money else []
            return self._join(prefix + await self._collect(c, u, tms))

        if u.abuse:
            c.status, c.draft, c.confirming = "closed", {}, False
            self.store.add_event(c.awb_key, "CLOSED_POLITELY")
            return [self._say(c, "close_politely")]
        if u.money:
            if c.confirming:
                return [self._say(c, "no_promise_short") + " " + self._read_back(c)]
            if "rto" not in self._rules(c).actions:
                return [self._say(c, "no_promise_short") + " " + self._ask_day(c)]
            return [self._say(c, "no_promise")]
        if u.asks_next and not (u.asks_what or u.asks_where):
            return self._what_is_left(c)
        if u.asks_what or u.asks_where:
            return self._explain(c, u)

        if u.address_wrong:
            c.draft, c.confirming, c.asked = {}, False, "address"
            return [self._say(c, "open_ADDRESS_ISSUE" if c.ndr["reason_code"] == "ADDRESS_ISSUE" else "ask_address")]

        if u.undecided:
            return [self._say(c, "take_time")]  # keeps the draft; the reminder follows up

        if c.confirming and u.guessed and u.yes:
            return [self._read_back(c)]
        if c.confirming and u.no:
            c.confirming = False
            was_rto = c.draft.pop("rto", None)
            if "address" in c.draft:
                c.asked = "address"
            c.draft = {}
            return [self._ask_day(c)] if was_rto else [self._say(c, "ask_change")]
        if c.status == "resolved":
            return [self._say(c, "welcome")] if u.thanks else [] if u.yes else self._unclear(c)
        if u.yes and not c.confirming and "day" in c.draft and "slot" not in c.draft:
            return self._check_slot(c)  # we asked for the time of day; keep the day they chose
        if u.wants or (u.yes and c.ndr["reason_code"] != "COD_NOT_READY"):
            c.draft.pop("rto", None)
            c.confirming = False
            if c.ndr["reason_code"] == "ADDRESS_ISSUE" and "address" not in c.done:
                return [self._opening(c)]
            return [self._ask_day(c)]
        if u.yes:
            return [self._opening(c)]
        return self._unclear(c)

    def _rules(self, c: Conversation) -> Rules:
        return self.brands.of(c.ndr["brand"])

    def _not_allowed(self, c: Conversation, u: Understanding) -> str:
        """What the customer wants that this brand leaves to the desk."""
        allowed = self._rules(c).actions
        no_parcel = u.refuse or (u.no and not c.confirming and not u.has_choice and c.status == "open" and not c.draft
                                 and c.asked != "day" and c.ndr["reason_code"] == "CUSTOMER_REFUSED")
        if no_parcel and "rto" not in allowed:
            return "return orders"
        if u.prepaid and "prepaid" not in allowed:
            return "switch to online payment"
        if (u.address or u.address_wrong) and "address" not in allowed:
            return "change addresses"
        return ""

    def _explain(self, c: Conversation, u: Understanding) -> list[str]:
        """Answer the question first, then come back to the delivery."""
        n = c.ndr
        order = {"brand": n["brand"], "item": n["items"][0]["name"] if n["items"] else n["awb"]}
        texts = [] if not u.asks_what else [self._say(c, "about_what", **order)]
        settled = c.outcome == "rto" or (c.outcome == "reattempt" and bool(c.booked))
        if c.outcome == "rto":
            texts.append(self._say(c, "where_returning"))
        elif settled:
            texts.append(self._say(c, "where_booked", **self._slot_words(c, c.booked)))
        elif not texts:
            texts.append(self._say(c, "about_where", **order))
        if c.confirming or not settled:
            # Also when a change is waiting for a "yes": they must see again what it would confirm.
            texts.append(self._next_question(c))
        return self._join(texts)

    def _next_question(self, c: Conversation) -> str:
        """What we still need, for someone who already knows why we are writing."""
        if c.confirming:
            return self._read_back(c)
        if c.done or c.ndr["reason_code"] in ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"):
            return self._ask_day(c)
        return self._opening(c)

    def _what_is_left(self, c: Conversation) -> list[str]:
        if c.outcome == "rto" and not c.confirming:
            return self._join([self._say(c, "where_returning"), self._say(c, "nothing_left")])
        if c.outcome == "reattempt" and not c.confirming:
            booked = [self._say(c, "where_booked", **self._slot_words(c, c.booked))] if c.booked else []
            return self._join(booked + [self._say(c, "nothing_left")])
        return self._join([self._say(c, "one_thing_left"), self._next_question(c)])

    async def _link_again(self, c: Conversation, tms: TMSClient) -> list[str]:
        """The same link once more; if that does not help either, a person must."""
        link = None
        if not c.link_resent:
            try:
                link = (await tms.get_shipment(c.ndr["awb"])).payment_link
            except (TMSUnavailable, TMSRejected):
                pass
        if not link:
            return self._hand_off(c, "payment link does not work", self._say(c, "handoff"))
        c.link_resent = True
        texts = [self._say(c, "link_again", link=link)]
        return self._join(texts + ([self._next_question(c)] if c.waiting else []))

    def _changes(self, c: Conversation, u: Understanding) -> bool:
        """Whether a message says something different from the draft that was read back."""
        d, address = c.draft, c.draft.get("address", {})
        return bool(
            (u.day and u.day.isoformat() != d.get("day")) or (u.slot and u.slot not in ("any", d.get("slot")))
            or (u.prepaid and not d.get("prepaid")) or (u.cash and d.get("prepaid"))
            or any(v is not None and v != address.get(k) for k, v in vars(u.address).items()))

    async def _collect(self, c: Conversation, u: Understanding, tms: TMSClient) -> list[str]:
        d = c.draft
        if u.prepaid:
            d["prepaid"] = True
        if u.address:
            self._merge_address(c, u)
        if u.day:
            d["day"] = u.day.isoformat()
        elif u.any_day and "day" not in d:
            d["day"] = self._next_day().isoformat()
        if u.slot:
            d["slot"] = u.slot
        c.confirming = False

        if "address" in d:
            missing = await self._check_address(c, tms)
            if missing:
                return missing
        if "day" in d or "slot" in d:
            return self._check_slot(c)
        return self._confirm(c)

    def _merge_address(self, c: Conversation, u: Understanding) -> None:
        old, remark = c.ndr["address"], (c.ndr.get("courier_remark") or "").lower()
        a = c.draft.setdefault("address", {})
        a.update({k: v for k, v in vars(u.address).items() if v is not None})
        a.setdefault("city", old["city"])
        # Keep the parts on file that nobody has called wrong. The read-back shows them.
        if "line1" not in a and "house number" not in remark:
            a["line1"] = old["line1"]
        if "pincode" not in a and "pincode" not in remark:
            a["pincode"] = old["pincode"]
        if "house number" in remark and re.fullmatch(r"[^,]{1,20}", a.get("line1", "")) and not a.get("whole"):
            a["line1"], a["whole"] = f"{a['line1']}, {old['line1']}", True

    async def _check_address(self, c: Conversation, tms: TMSClient) -> Optional[list[str]]:
        """Ask for what is missing or wrong. None when the address is complete and served."""
        a = c.draft["address"]
        pincode = a.get("pincode")
        if pincode and a.get("checked") != pincode:
            problem = await self._pincode_problem(pincode, tms)
            if problem == "unserved_pincode" and pincode == c.unserved:
                return self._hand_off(c, f"pincode {pincode} not served", self._say(c, "handoff"))
            c.unserved = pincode if problem == "unserved_pincode" else ""
            if problem:
                del a["pincode"]
                c.asked = "pincode"
                c.bad_pincodes += 1
                if c.bad_pincodes >= MAX_BAD_PINCODES:
                    return self._hand_off(c, "pincode not accepted", self._say(c, "handoff"))
                return [self._say(c, problem, pincode=pincode)]
            a["checked"] = pincode
            # Someone who moved city gives a new pincode but rarely names the city.
            a["city"] = CITY_OF_PINCODE.get(pincode[:3], a["city"])
        for part, question in (("line1", "address"), ("pincode", "pincode")):
            if part not in a:
                c.asked = question
                return [self._say(c, f"ask_{part}")]
        # The read-back invites a landmark instead of asking for one first: a "yes" is then enough.
        a.setdefault("landmark", None)
        c.asked = ""
        return None

    async def _pincode_problem(self, pincode: str, tms: TMSClient) -> Optional[str]:
        if not re.fullmatch(r"[1-9]\d{5}", pincode):
            return "bad_pincode"
        try:
            check = await tms.check_pincode(pincode)
        except TMSUnavailable:
            return None  # the address write checks it again
        except TMSRejected:
            return "bad_pincode"
        return None if check.valid and check.serviceable else "unserved_pincode" if check.valid else "bad_pincode"

    def _next_day(self) -> date:
        now = self.now()
        return next(x for x in open_days(now) if x > now.date())

    def _slot_closed(self, c: Conversation) -> bool:
        d = c.draft
        return bool(d.get("day") and d.get("slot")) and d["slot"] not in open_slots(date.fromisoformat(d["day"]), self.now())

    def _check_slot(self, c: Conversation) -> list[str]:
        d, now = c.draft, self.now()
        slot = d.get("slot")
        if "day" not in d:
            d["day"] = self._next_day().isoformat()
        day = date.fromisoformat(d["day"])
        free = open_slots(day, now)
        if slot == "any" and free:
            slot = d["slot"] = free[0]
        if not free or (slot and slot not in free):
            day, slot = nearest(day, None if slot == "any" else slot, now)
            d["day"] = day.isoformat()
            if slot is None:
                d.pop("slot", None)
                return [self._say(c, "not_available") + " " + self._ask_slot(c, day)]
            return [self._say(c, "not_available") + " " + self._confirm(c)[0]]
        return self._confirm(c) if slot else [self._ask_slot(c, day)]

    # --- acting ---

    def _writes(self, d: dict) -> list[tuple[str, dict]]:
        if "rto" in d:
            return [("rto", {"reason": d["rto"]})]
        writes: list[tuple[str, dict]] = []
        if "address" in d:
            a = d["address"]
            writes.append(("address", {k: a[k] or "" for k in ("line1", "landmark", "city", "pincode")}))
        if d.get("prepaid"):
            writes.append(("prepaid", {}))
        if d.get("day") and d.get("slot"):
            writes.append(("reattempt", {"date": d["day"], "slot": d["slot"], "note": NOTE}))
        return writes

    async def _write(self, c: Conversation, tms: TMSClient, by_desk: bool = False) -> list[str]:
        awb, d, said = c.ndr["awb"], c.draft, []
        c.confirming, c.unclear = False, 0
        for action, payload in self._writes(d):
            if not by_desk and action not in self._rules(c).actions:
                # The rules may have changed since the bot read this back.
                return said + self._hand_off(c, f"{action} is not allowed for this brand", self._say(c, "handoff"))
            try:
                result = await self.ledger.apply(tms, c.ndr_key, awb, action, payload)
                resent = action == "prepaid" and result is None
                if resent:  # switched earlier: the same link is sent again
                    result = await tms.get_shipment(awb)
            except TMSRejected as exc:
                self.store.add_event(c.awb_key, "TMS_REFUSED", f"{action} {exc.code}")
                if exc.code == "NOT_SERVICEABLE" and action == "address":
                    pincode = d["address"].pop("pincode")
                    c.asked = "pincode"
                    return [self._say(c, "unserved_pincode", pincode=pincode)]
                if exc.code == "BAD_DATE":
                    d.pop("day"), d.pop("slot")
                    return self._join(said + [self._ask_day(c)])
                return said + self._hand_off(c, f"TMS refused {action}", self._say(c, "handoff"))
            except (TMSUnavailable, TMSMismatch, ValueError):
                self.store.add_event(c.awb_key, "TMS_NOT_CONFIRMED", action)
                return said + self._hand_off(c, f"{action} not confirmed", self._say(c, "not_saved"))
            c.done.append(action)
            if action == "reattempt":
                c.booked = {"day": payload["date"], "slot": payload["slot"]}
            final = action in ("reattempt", "rto")
            if not c.resolved_at or (final and not {"reattempt", "rto"} & set(c.done[:-1])):
                c.resolved_at = self.store.now()  # an address or payment change is not the end of it
            if not resent:
                self.store.add_event(c.awb_key, "TMS_" + action.upper(), self._event_detail(action, payload))
            said.append(self._done_text(c, action, result))
            if action in ("address", "prepaid"):
                d.pop(action)  # if the next write fails, only that one is left
        booked = "day" in d or "rto" in d
        c.draft, c.status = {}, "resolved"
        if not by_desk and not booked and "reattempt" not in c.done:
            # An address or payment change does not book a delivery in the TMS.
            said.append(self._ask_day(c))
        return self._join(said)

    async def _opt_out(self, c: Conversation, tms: TMSClient) -> list[str]:
        # Saved first: even if the TMS is down, nothing more may be sent.
        c.status, c.draft, c.confirming, c.agent = "opted_out", {}, False, ""
        self.store.save(c)
        self.store.add_event(c.awb_key, "OPTED_OUT")
        try:
            await self.ledger.apply(tms, c.ndr_key, c.ndr["awb"], "opt_out", {})
            self.store.add_event(c.awb_key, "TMS_OPT_OUT")
        except (TMSRejected, TMSUnavailable, TMSMismatch):
            self.store.add_event(c.awb_key, "TMS_NOT_CONFIRMED", "opt_out")
        return [self._say(c, "opted_out")]

    def _hand_off(self, c: Conversation, why: str, *texts: str) -> list[str]:
        c.status, c.confirming = "handoff", False
        self.store.add_event(c.awb_key, "HANDED_TO_DESK", why)
        return list(texts)

    def _unclear(self, c: Conversation) -> list[str]:
        c.unclear += 1
        if c.unclear >= MAX_UNCLEAR:
            return self._hand_off(c, "not understood", self._say(c, "handoff"))
        if c.status == "resolved" and not c.waiting:
            return [self._say(c, "steer")]  # all booked; there is nothing left to ask
        question = self._read_back(c) if c.confirming else self._ask_day(c) if c.status == "resolved" else self._opening(c)
        return [self._say(c, "steer") + " " + question]

    # --- wording ---

    def _say(self, c: Conversation, name: str, **values: str) -> str:
        return say(name, c.language, self._rules(c).tone, **values)

    def _opening(self, c: Conversation) -> str:
        reason = c.ndr["reason_code"]
        known = reason in ("ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY", "FUTURE_DELIVERY_REQUESTED")
        name, allowed = "open_" + (reason if known else "CUSTOMER_NOT_REACHABLE"), self._rules(c).actions
        for action, asks in (("rto", "CUSTOMER_REFUSED"), ("prepaid", "COD_NOT_READY")):
            if reason == asks and action not in allowed:
                name += f"_no_{action}"
        return self._say(c, name)

    def _ask_day(self, c: Conversation) -> str:
        now = self.now()
        c.asked = "day"
        return self._say(c, "ask_day", days=", ".join(day_text(d, now.date(), c.language) for d in open_days(now)))

    def _ask_slot(self, c: Conversation, day: date) -> str:
        now = self.now()
        c.asked = "day"
        text = self._say(c, "ask_slot", day=day_text(day, now.date(), c.language),
                         slots=", ".join(slot_text(s, c.language) for s in open_slots(day, now)))
        return text[0].upper() + text[1:]

    def _confirm(self, c: Conversation) -> list[str]:
        invited = "address" in c.draft and c.draft["address"]["landmark"] is None
        c.confirming, c.asked = True, "address" if invited else ""  # so that "near city mall" is understood
        return [self._read_back(c)]

    def _read_back(self, c: Conversation) -> str:
        d, texts = c.draft, []
        if "rto" in d:
            return self._say(c, "confirm_rto_not_ordered" if "not ordered" in d["rto"] else "confirm_rto")
        if "address" in d:
            a = d["address"]
            whole = ", ".join(x for x in (a["line1"], a["landmark"], a["city"], a["pincode"]) if x)
            texts.append(self._say(c, "confirm_address", address=whole))
            if a["landmark"] is None:
                texts.append(self._say(c, "add_landmark"))
        if d.get("prepaid"):
            texts.append(self._say(c, "confirm_prepaid"))
        if d.get("day") and d.get("slot"):
            texts.append(self._say(c, "confirm_slot", **self._slot_words(c, d)))
        return " ".join(texts)

    def _slot_words(self, c: Conversation, d: dict) -> dict[str, str]:
        return {"day": day_text(date.fromisoformat(d["day"]), self.now().date(), c.language),
                "slot": slot_text(d["slot"], c.language)}

    def _done_text(self, c: Conversation, action: str, result) -> str:
        if action == "reattempt":
            return self._say(c, "done_slot", **self._slot_words(c, c.draft))
        if action == "prepaid":
            return self._say(c, "done_prepaid", link=result.payment_link or "")
        return self._say(c, "done_" + action)

    @staticmethod
    def _event_detail(action: str, payload: dict) -> str:
        return f"{payload['date']} {payload['slot']}" if action == "reattempt" else payload.get("reason", "")

    @staticmethod
    def _join(texts: list[str]) -> list[str]:
        return [" ".join(texts)] if texts else []

    def _send(self, c: Conversation, texts: list[str], event: str = "BOT_REPLIED") -> list[str]:
        for text in texts:
            self.store.add_message(c.id, "bot", text)
            self.store.add_event(c.awb_key, event)
        self.store.save(c)
        return texts
