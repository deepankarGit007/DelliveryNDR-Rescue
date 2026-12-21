from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Callable, Optional

from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .agent.flow import Agent
from .config import Settings, load_settings
from .ledger import WriteLedger
from .llm import LLM
from .store import Store
from .tms import TMSClient, TMSRejected, TMSUnavailable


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
    make_tms = make_tms or (lambda key: TMSClient(settings.tms_base_url, key))
    clients: dict[str, TMSClient] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        for client in clients.values():
            await client.aclose()
        if agent.llm:
            await agent.llm.aclose()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    if settings.eval_hooks:
        app.include_router(eval_routes(agent, clients, make_tms))
    return app


def eval_routes(agent: Agent, clients: dict[str, TMSClient], make_tms: Callable[[str], TMSClient]) -> APIRouter:
    router = APIRouter(prefix="/api/eval")
    # Keys stay in memory only, so a conversation cannot continue after a restart.
    key_of: dict[str, str] = {}

    @router.post("/conversations")
    async def start(body: StartRequest) -> dict:
        tms = clients.get(body.tms_api_key) or clients.setdefault(body.tms_api_key, make_tms(body.tms_api_key))
        try:
            ndr = await tms.get_ndr(body.awb)
        except TMSRejected as exc:
            raise HTTPException(401 if exc.status in (401, 403) else 404, "The TMS refused this key or AWB")
        except TMSUnavailable:
            raise HTTPException(503, "The TMS is not answering")
        if ndr is None:
            raise HTTPException(404, "No NDR for this AWB")
        conversation, texts = agent.start(ndr)
        key_of[conversation.id] = body.tms_api_key
        return {"conversation_id": conversation.id, "messages": [{"text": t} for t in texts]}

    @router.post("/conversations/{conversation_id}/messages")
    async def message(conversation_id: str, body: MessageRequest) -> dict:
        key = key_of.get(conversation_id)
        texts = await agent.reply(conversation_id, body.text, clients[key]) if key else None
        if texts is None:
            raise HTTPException(404, "No such conversation")
        return {"messages": [{"text": t} for t in texts]}

    return router
