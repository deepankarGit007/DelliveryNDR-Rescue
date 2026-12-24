"""The ops console: login, live list, conversation view, takeover, desk actions and metrics."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import deque
from datetime import date, datetime
from statistics import median
from typing import Any, Literal, Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent.flow import Agent, DeskError
from .agent.replies import day_text
from .agent.slots import open_days, open_slots
from .agent.understand import MONEY, norm
from .config import Settings
from .connections import Connections
from .store import Conversation
from .tms import TMSError
from .web import STATIC

COOKIE = "ops_session"
SESSION_HOURS = 12
LOGIN_TRIES_A_MINUTE = 10
PAGE_SIZE = 50
REAL = ("feed", "demo")  # automated test chats do not count in the numbers


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200, repr=False)


class DeskMessage(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    confirmed: bool = False


class Reattempt(BaseModel):
    action: Literal["reattempt"]
    day: date
    slot: Literal["morning", "afternoon", "evening"]


class AddressChange(BaseModel):
    action: Literal["address"]
    line1: str = Field(min_length=3, max_length=200)
    landmark: str = Field(default="", max_length=100)
    pincode: str = Field(pattern=r"^[1-9]\d{5}$")


class PaymentLink(BaseModel):
    action: Literal["prepaid"]


class ReturnParcel(BaseModel):
    action: Literal["rto"]


# Only these decide what happens to the parcel.
SETTLED = {"reattempt", "rto"}


def state_of(c: Conversation) -> str:
    """The one word the console shows and filters by."""
    if c.agent:
        return "agent"
    if c.status == "open" or c.waiting:
        return "waiting"
    if c.status == "resolved" and not SETTLED & set(c.done):
        return "closed"  # the desk ended it after a payment link or a new address, with no delivery day
    return c.status


def metrics(rows: list[dict[str, Any]], llm_rupees: float) -> dict[str, Any]:
    real = [r for r in rows if r["conversation"].source in REAL]
    contacted = [r for r in real if r["last_sender"]]
    # A new address or a payment link alone is not a result yet: the parcel still has no delivery day.
    resolved = [r for r in contacted if SETTLED & set(r["conversation"].done)]
    # Saved from a return so far: a new delivery is booked.
    rescued = [r for r in resolved if r["conversation"].outcome != "rto"]
    minutes = []
    for r in resolved:
        c = r["conversation"]
        if c.resolved_at:
            failed = datetime.fromisoformat(c.ndr["attempted_at"].replace("Z", "+00:00"))
            minutes.append(max(0.0, (datetime.fromisoformat(c.resolved_at) - failed).total_seconds() / 60))
    return {
        "contacted": len(contacted),
        "replied": sum(r["replies"] > 0 for r in contacted),
        "resolved": len(resolved),
        "rescued": len(rescued),
        "rescued_percent": round(100 * len(rescued) / len(contacted), 1) if contacted else None,
        "minutes_to_resolve": round(median(minutes), 1) if minutes else None,
        "ai_rupees": round(llm_rupees, 2),
        "rupees_per_rescue": round(llm_rupees / len(rescued), 3) if rescued else None,
    }


def ops_routes(agent: Agent, connections: Connections, settings: Settings) -> APIRouter:
    router = APIRouter()
    secret = (settings.session_secret or secrets.token_hex(32)).encode()
    tries: deque[float] = deque()

    def sign(value: str) -> str:
        return hmac.new(secret, value.encode(), hashlib.sha256).hexdigest()

    def logged_in(ops_session: Optional[str] = Cookie(default=None)) -> str:
        user, _, rest = (ops_session or "").partition("|")
        expires, _, signature = rest.partition("|")
        if not (hmac.compare_digest(signature.encode(), sign(f"{user}|{expires}").encode())
                and expires.isdigit() and int(expires) > time.time()):
            raise HTTPException(401, "Please log in")
        return user

    def find(conversation_id: str) -> Conversation:
        c = agent.store.load(conversation_id)
        if c is None:
            raise HTTPException(404, "This chat does not exist")
        return c

    @router.get("/ops", include_in_schema=False)
    async def page() -> FileResponse:
        return FileResponse(STATIC / "ops.html")

    @router.post("/api/ops/login")
    async def login(body: Login, request: Request, response: Response) -> dict[str, str]:
        now = time.monotonic()
        while tries and tries[0] < now - 60:
            tries.popleft()
        if len(tries) >= LOGIN_TRIES_A_MINUTE:
            raise HTTPException(429, "Too many attempts. Try again in a minute")
        right = hmac.compare_digest(body.username.encode(), settings.ops_username.encode())
        right &= hmac.compare_digest(body.password.encode(), settings.ops_password.encode())
        if not right:
            tries.append(now)
            raise HTTPException(401, "Wrong username or password")
        value = f"{settings.ops_username}|{int(time.time()) + SESSION_HOURS * 3600}"
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, f"{value}|{sign(value)}", max_age=SESSION_HOURS * 3600,
                            httponly=True, secure=secure, samesite="strict")
        return {"user": settings.ops_username}

    @router.post("/api/ops/logout")
    async def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @router.get("/api/ops/conversations")
    async def listing(_: str = Depends(logged_in), state: str = "", reason: str = "", language: str = "", brand: str = "",
                      source: str = "", q: str = "", offset: int = 0) -> dict[str, Any]:
        rows = agent.store.rows()
        q = q.strip().lower()

        def fits(c: Conversation) -> bool:
            n = c.ndr
            return ((c.source == source if source else c.source in REAL)
                    and (not reason or n["reason_code"] == reason) and (not language or c.language == language)
                    and (not brand or n["brand"] == brand)
                    and (not q or any(q in str(v).lower() for v in (n["awb"], n["customer"]["name"], n["customer"]["phone"]))))

        fitting = [r for r in rows if fits(r["conversation"])]
        counts: dict[str, int] = {}
        for r in fitting:
            key = state_of(r["conversation"])
            counts[key] = counts.get(key, 0) + 1
        shown = [r for r in fitting if not state or state_of(r["conversation"]) in state.split(",")]
        offset = max(0, offset)
        return {
            "metrics": metrics(rows, agent.store.llm_cost_for(REAL)),
            "brands": sorted({r["conversation"].ndr["brand"] for r in rows}),
            "counts": counts,
            "total": len(shown),
            "rows": [{
                "id": r["conversation"].id, "awb": r["conversation"].ndr["awb"], "brand": r["conversation"].ndr["brand"],
                "customer": r["conversation"].ndr["customer"]["name"], "city": r["conversation"].ndr["address"]["city"],
                "reason": r["conversation"].ndr["reason_code"], "language": r["conversation"].language,
                "state": state_of(r["conversation"]), "outcome": r["conversation"].outcome, "agent": r["conversation"].agent,
                "last_text": r["last_text"][:140], "last_sender": r["last_sender"], "updated_at": r["updated_at"],
            } for r in shown[offset:offset + PAGE_SIZE]],
        }

    @router.get("/api/ops/conversations/{conversation_id}")
    async def detail(conversation_id: str, user: str = Depends(logged_in)) -> dict[str, Any]:
        c, now = find(conversation_id), agent.now()
        n = c.ndr
        return {
            "id": c.id, "awb": n["awb"], "brand": n["brand"], "source": c.source, "language": c.language,
            "reason": n["reason_code"], "remark": n.get("courier_remark") or "", "attempt_no": n["attempt_no"],
            "attempted_at": n["attempted_at"], "cod_amount": n["cod_amount"], "link_sent": "prepaid" in c.done,
            "items": [f"{i['name']} x {i['qty']}" for i in n["items"]],
            "customer": n["customer"], "address": n["address"],
            "state": state_of(c), "outcome": c.outcome, "agent": c.agent, "mine": c.agent == user,
            "rules": agent.brands.of(n["brand"]).model_dump(),
            "messages": agent.store.messages(c.id), "timeline": agent.store.timeline(c.awb_key),
            "days": [{"day": d.isoformat(), "label": day_text(d, now.date(), "en"), "slots": open_slots(d, now)}
                     for d in open_days(now)],
        }

    @router.post("/api/ops/conversations/{conversation_id}/{verb}")
    async def desk(conversation_id: str, verb: Literal["takeover", "handback", "close"],
                   user: str = Depends(logged_in)) -> dict[str, Any]:
        find(conversation_id)
        act = {"takeover": agent.take_over, "handback": agent.hand_back, "close": agent.close}[verb]
        await _allowed(act(conversation_id, user))
        return await detail(conversation_id, user)

    # These two have their own paths because they carry a body.
    @router.post("/api/ops/messages/{conversation_id}")
    async def message(conversation_id: str, body: DeskMessage, user: str = Depends(logged_in)) -> dict[str, Any]:
        find(conversation_id)
        if not body.text.strip():
            raise HTTPException(422, "Write a message first")
        if MONEY.search(norm(body.text)) and not body.confirmed:
            raise HTTPException(409, {"needs_confirmation": True})
        await _allowed(agent.desk_message(conversation_id, user, body.text.strip()))
        return await detail(conversation_id, user)

    @router.post("/api/ops/changes/{conversation_id}")
    async def change(conversation_id: str, body: Reattempt | AddressChange | PaymentLink | ReturnParcel,
                     user: str = Depends(logged_in)) -> dict[str, Any]:
        tms = connections.of(find(conversation_id))
        if tms is None:
            raise HTTPException(409, "This chat has no TMS connection")
        payload = body.model_dump(mode="json", exclude={"action"})
        await _allowed(agent.desk_action(conversation_id, user, body.action, payload, tms))
        return await detail(conversation_id, user)

    return router


async def _allowed(work) -> None:
    try:
        await work
    except DeskError as exc:
        raise HTTPException(409, str(exc))
    except TMSError:
        raise HTTPException(503, "The TMS is not answering. Try again")
