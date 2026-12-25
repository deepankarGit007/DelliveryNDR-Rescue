from __future__ import annotations

import asyncio
import hashlib
import os
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from pathlib import Path
from typing import Callable, Optional

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent.flow import Agent
from .config import Settings, load_settings
from .connections import Connections
from .ledger import WriteLedger
from .llm import LLM
from .ops import ops_routes
from .store import Store
from .tms import TMSClient, TMSRejected, TMSUnavailable
from .web import STATIC, chat_routes
from .worker import Worker


class StartRequest(BaseModel):
    awb: str
    tms_api_key: str = Field(repr=False)


class MessageRequest(BaseModel):
    text: str


def create_app(settings: Optional[Settings] = None, agent: Optional[Agent] = None,
               make_tms: Optional[Callable[[str], TMSClient]] = None) -> FastAPI:
    settings = settings or load_settings()
    if agent is None:
        # Without a key the bot still works, on rules alone.
        llm = LLM(settings.llm_api_key, settings.llm_model, settings.llm_base_url) if settings.llm_api_key else None
        agent = Agent(Store(settings.database_path), WriteLedger(settings.database_path), llm=llm)
    connections = Connections(make_tms or (lambda key: TMSClient(settings.tms_base_url, key)), settings.tms_api_key)
    worker = Worker(agent, connections, poll_seconds=settings.poll_seconds,
                    contact_within=timedelta(hours=settings.contact_within_hours),
                    reminder_after=timedelta(minutes=settings.reminder_minutes))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(worker.run())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await connections.aclose()
        if agent.llm:
            await agent.llm.aclose()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        try:
            response = await call_next(request)
        except UnicodeEncodeError:  # half an emoji, or a TMS key with letters no key can have
            response = JSONResponse({"detail": "The text has characters that cannot be read"}, 400)
        if not request.url.path.startswith("/docs"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["Referrer-Policy"] = "no-referrer"  # chat links must not leak to the payment site
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/health")
    async def health() -> dict[str, Optional[str]]:
        folder = Path(settings.database_path).resolve().parent
        kept = any(os.path.ismount(p) for p in (folder, *folder.parents) if p != Path(p.anchor))
        return {"status": "ok", "storage": "volume" if kept else "local folder", "data_since": agent.store.data_since()}

    app.include_router(chat_routes(agent, connections, settings.demo_page))
    if settings.ops_username and settings.ops_password:
        app.include_router(ops_routes(agent, connections, settings))
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    if settings.eval_hooks:
        app.include_router(eval_routes(agent, connections))
    return app


def eval_routes(agent: Agent, connections: Connections) -> APIRouter:
    router = APIRouter(prefix="/api/eval")

    @router.post("/conversations")
    async def start(body: StartRequest) -> dict:
        try:
            ndr = await connections.client(body.tms_api_key).get_ndr(body.awb)
        except TMSRejected as exc:
            raise HTTPException(401 if exc.status in (401, 403) else 404, "The TMS refused this key or AWB")
        except TMSUnavailable:
            raise HTTPException(503, "The TMS is not answering")
        if ndr is None:
            raise HTTPException(404, "No NDR for this AWB")
        # With our own key these are our customers: the poller must see this chat, and a STOP in it.
        ours = connections.own is connections.client(body.tms_api_key)
        account = "" if ours else hashlib.sha256(body.tms_api_key.encode()).hexdigest()[:16]
        conversation, texts = agent.start(ndr, "eval", account)
        connections.bind(conversation, body.tms_api_key)
        return {"conversation_id": conversation.id, "messages": [{"text": t} for t in texts]}

    @router.post("/conversations/{conversation_id}/messages")
    async def message(conversation_id: str, body: MessageRequest) -> dict:
        c = agent.store.load(conversation_id)
        tms = connections.of(c) if c and c.source == "eval" else None
        texts = await agent.reply(conversation_id, body.text, tms) if tms else None
        if texts is None:
            raise HTTPException(404, "No such conversation")
        return {"messages": [{"text": t} for t in texts]}

    return router
