from pathlib import Path
import asyncio

from fastapi.testclient import TestClient

from app.agent.flow import Agent
from app.config import Settings
from app.ledger import WriteLedger
from app.main import create_app
from app.store import Store
from app.tms import TMSClient
from test_ops import Desk
from fake_tms import FakeTMS
from test_flow import NOW


def site(tms=None, **settings):
    tms = tms or FakeTMS()
    agent = Agent(Store(":memory:"), WriteLedger(":memory:"), now=lambda: NOW)
    app = create_app(Settings("https://tms.test", ":memory:", True, **{"tms_api_key": "own", "demo_page": True, **settings}),
                     agent, lambda key: TMSClient("https://tms.test", key, transport=tms, today=lambda: NOW.date()))
    return TestClient(app), agent, tms


def start(web, reason="CUSTOMER_NOT_REACHABLE", language="en"):
    reply = web.post("/api/demo", json={"reason": reason, "language": language})
    return "/api/chat/" + reply.json()["conversation_id"]


def test_a_customer_can_book_on_the_page():
    web, _, tms = site()
    chat = start(web, language="hinglish")
    assert web.get("/").status_code == web.get(chat.replace("/api", "")).status_code == 200
    first = web.get(chat).json()
    assert first["messages"][0]["sender"] == "bot" and first["messages"][0]["text"].startswith("Namaste")
    web.post(chat + "/messages", json={"text": "kal shaam"})
    last = web.post(chat + "/messages", json={"text": "haan"}).json()
    assert last["status"] == "resolved" and len(last["messages"]) == 5 and len(tms.applied) == 1


def test_the_page_shows_no_address_or_phone():
    web, _, _ = site()
    text = web.get(start(web)).text
    assert "9000000000" not in text and "Test Road" not in text and "Test Person" not in text


def test_bad_requests():
    web, _, _ = site()
    chat = start(web)
    assert web.get("/api/chat/nope").status_code == 404
    assert web.post("/api/chat/nope/messages", json={"text": "hi"}).status_code == 404
    assert web.post(chat + "/messages", json={"text": ""}).status_code == 422
    assert web.post(chat + "/messages", json={"text": "x" * 1001}).status_code == 422
    assert web.post("/api/demo", json={"reason": "X", "language": "en"}).status_code == 422


def test_limits_on_the_public_pages():
    web, _, _ = site()
    chat = [start(web) for _ in range(6)][0]
    assert web.post("/api/demo", json={"reason": "ADDRESS_ISSUE", "language": "en"}).status_code == 429
    codes = {web.post(chat + "/messages", json={"text": "tomorrow"}).status_code for _ in range(40)}
    assert codes == {200, 429}


def test_demo_page_can_be_switched_off():
    web, _, _ = site(demo_page=False)
    assert web.get("/").status_code == 404 and web.post("/api/demo", json={}).status_code == 404


def test_pages_cannot_run_foreign_scripts():
    web, _, _ = site()
    assert web.get("/").headers["Content-Security-Policy"].startswith("default-src 'self'")


def test_app_starts_and_stops_its_worker():
    tms = FakeTMS(2)
    for row in tms.ndrs:
        row["attempted_at"] = NOW.isoformat()
    web, agent, _ = site(tms, poll_seconds=300)

    async def wait():
        for _ in range(100):
            if agent.store.latest_for_ndr("NDR1"):
                return True
            await asyncio.sleep(0.01)

    with web:
        assert web.portal.call(wait)


def test_the_start_page_leads_to_the_console():
    page = (Path(__file__).parent.parent / "app/static/index.html").read_text(encoding="utf-8")
    assert 'href="/ops"' in page and "README" in page and page.count('target="_blank" rel="noopener"') == 2


def test_half_an_emoji_is_not_a_server_error():
    d = Desk()
    cid = d.chat()
    json_header = {"content-type": "application/json"}
    reply = d.web.post(f"/api/chat/{cid}/messages", content=b'{"text": "tomorrow evening \\ud83d"}', headers=json_header)
    assert reply.status_code == 400 and "cannot be read" in reply.json()["detail"]
    assert d.web.post("/api/ops/login", content=b'{"username": "\\ud83d"}', headers=json_header).status_code == 400
    awb = d.see(cid)["awb"]
    assert d.web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "ключ"}).status_code == 400
