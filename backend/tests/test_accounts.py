"""Different TMS accounts, and many chats at once, through the eval endpoints."""
import asyncio

import httpx

from app.agent.flow import Agent
from app.config import Settings
from app.ledger import WriteLedger
from app.main import create_app
from app.store import Store
from app.tms import TMSClient
from fake_tms import FakeTMS
from test_flow import NOW


def play(accounts, chats):
    """`chats` is a list of (account, awb, turns), played at the same time in groups."""
    app = create_app(Settings("https://tms.test", ":memory:", True),
                     Agent(Store(":memory:"), WriteLedger(":memory:"), now=lambda: NOW),
                     lambda key: TMSClient("https://tms.test", key, transport=accounts[key], today=lambda: NOW.date()))

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://app") as http:
            async def chat(account, awb, turns):
                body = {"awb": awb, "tms_api_key": account}
                started = (await http.post("/api/eval/conversations", json=body)).json()
                for text in turns:
                    await http.post(f"/api/eval/conversations/{started['conversation_id']}/messages", json={"text": text})
                return len(started["messages"])
            return [await asyncio.gather(*(chat(*c) for c in group)) for group in chats]
    return asyncio.run(run())


def test_accounts_with_the_same_ids_do_not_mix():
    tms = {name: FakeTMS(1) for name in "abc"}
    book = ["tomorrow evening", "yes"]
    opened = play(tms, [[("a", "AWB0", book)], [("b", "AWB0", book)], [("a", "AWB0", ["STOP"])], [("c", "AWB0", book)],
                        [("a", "AWB0", [])]])
    assert [len(t.applied) for t in tms.values()] == [2, 1, 1]
    assert opened == [[1], [1], [1], [1], [0]]  # only account a opted out


def test_many_chats_at_once_book_once_each():
    tms = FakeTMS(8)
    tms.faults.extend(["lost", None, None, "lost_500"] * 2)
    play({"busy": tms}, [[("busy", f"AWB{i}", ["tomorrow evening", "yes", "yes"]) for i in range(8)]])
    assert sorted(path for path, _ in tms.applied) == sorted(f"/v1/shipments/AWB{i}/reattempt" for i in range(8))


def test_a_chat_with_our_own_key_goes_on_after_a_restart():
    from app.connections import Connections
    from app.store import Conversation

    after_restart = Connections(lambda key: key, "own")
    mine, theirs = (Conversation(ndr={}, language="en", source="eval", account=a) for a in ("", "abc"))
    assert after_restart.of(mine) == "own" and after_restart.of(theirs) is None
