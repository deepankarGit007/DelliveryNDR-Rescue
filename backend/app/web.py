"""The customer's chat page and the demo start page."""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent.flow import Agent
from .connections import Connections
from .store import Conversation
from .tms import TMSError

STATIC = Path(__file__).resolve().parent / "static"
DEMOS_PER_MINUTE = 6  # each one uses the shared TMS key
MAX_MESSAGES = 60     # per conversation; the page is public


class DemoRequest(BaseModel):
    reason: Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED",
                    "COD_NOT_READY"]
    language: Literal["en", "hinglish", "hi", "ta"]
    brand: Literal["", "Sitara Demo"] = ""  # a made-up brand with strict rules, see brands.json


class ChatMessage(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


def chat_routes(agent: Agent, connections: Connections, demo_page: bool) -> APIRouter:
    router = APIRouter()

    def find(conversation_id: str) -> Conversation:
        # The random id in the link is the only key, as with a delivery tracking link.
        c = agent.store.load(conversation_id)
        if c is None:
            raise HTTPException(404, "This chat does not exist")
        return c

    def view(conversation_id: str) -> dict:
        c = find(conversation_id)
        return {
            "brand": c.ndr["brand"],
            "item": c.ndr["items"][0]["name"] if c.ndr["items"] else "",
            "language": c.language,
            "status": "agent" if c.agent else c.status,
            "messages": agent.store.messages(c.id),
        }

    @router.get("/chat/{conversation_id}", include_in_schema=False)
    async def chat_page(conversation_id: str) -> FileResponse:
        return FileResponse(STATIC / "chat.html")

    @router.get("/api/chat/{conversation_id}")
    async def read(conversation_id: str) -> dict:
        return view(conversation_id)

    @router.post("/api/chat/{conversation_id}/messages")
    async def send(conversation_id: str, body: ChatMessage) -> dict:
        c = find(conversation_id)
        tms = connections.of(c)
        if tms is None:
            raise HTTPException(409, "This chat can no longer be continued")
        if len(agent.store.messages(c.id)) >= MAX_MESSAGES:
            raise HTTPException(429, "This chat has reached its limit")
        if body.text.strip():
            await agent.reply(c.id, body.text.strip(), tms)
        return view(c.id)

    if not demo_page or connections.own is None:
        return router

    recent: deque[float] = deque()

    @router.get("/", include_in_schema=False)
    async def start_page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @router.post("/api/demo")
    async def demo(body: DemoRequest) -> dict:
        now = time.monotonic()
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= DEMOS_PER_MINUTE:
            raise HTTPException(429, "Too many new chats. Please try again in a minute")
        recent.append(now)
        try:
            ndr = await connections.own.create_test_ndr(body.reason, body.language)
        except TMSError:
            raise HTTPException(503, "The TMS is not answering. Please try again")
        if body.brand:
            ndr = ndr.model_copy(update={"brand": body.brand})
        # The poller may have found this NDR first.
        existing = agent.store.latest_for_ndr(ndr.ndr_id)
        return {"conversation_id": existing or agent.start(ndr, "demo")[0].id}

    return router
