import asyncio
import importlib.util
import json
from pathlib import Path

import httpx

from app.agent.flow import Agent
from app.config import Settings
from app.connections import Connections
from app.ledger import WriteLedger
from app.main import create_app
from app.store import Store
from app.tms import RateLimiter, TMSClient
from app.worker import Worker
from fake_tms import FakeTMS, ndr
from test_flow import NOW

spec = importlib.util.spec_from_file_location("fill_console", Path(__file__).parents[2] / "scripts/fill_console.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


async def no_wait(_):
    pass


def test_filling_the_console(monkeypatch):
    monkeypatch.setattr(script, "LOGIN", {"username": "desk", "password": "pw"})
    tms = FakeTMS()
    reasons = ["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED", "FUTURE_DELIVERY_REQUESTED"]
    for i in range(60):
        row = ndr(i)
        row.update(reason_code=reasons[i % 5], attempted_at=NOW.isoformat(), brand=["Plum", "boAt", "Snitch"][i % 3])
        row["customer"].update(name="Test Customer" if i == 0 else f"Person {i}", phone=f"90000000{i:02}",
                               preferred_language=["en", "hi", "ta", "hinglish"][i % 4])
        tms.ndrs.append(row)
    make = lambda key: TMSClient("https://tms.test", key, transport=tms, today=lambda: NOW.date(), sleep=no_wait,
                                 limiter=RateLimiter(sleep=no_wait, limit=100_000))
    agent = Agent(Store(":memory:"), WriteLedger(":memory:"), now=lambda: NOW)
    app = create_app(Settings("https://tms.test", ":memory:", False, tms_api_key="own", ops_username="desk", ops_password="pw"), agent, make)

    async def run():
        assert await Worker(agent, Connections(make, "own")).poll() == 60
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://app") as http:
            first = await script.fill(http, 0.01, 0, 0.02)
            writes = len(tms.applied)
            again = await script.fill(http, 0.01, 0, 0.02)
            metrics = (await http.get("/api/ops/conversations")).json()["metrics"]
        return first, writes, again, metrics

    first, writes, again, metrics = asyncio.run(run())
    assert sum(first.values()) == 59 and 3 <= first["no answer"] <= 20  # never the test customer
    assert set(again) <= {"no answer"} and len(tms.applied) == writes
    assert metrics["rescued"] >= 20 and metrics["resolved"] > metrics["rescued"]
    print(json.dumps(metrics), dict(first))
