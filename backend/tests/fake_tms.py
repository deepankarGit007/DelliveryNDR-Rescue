"""In-memory TMS that fails on request. Replies copy the shapes the sandbox returned."""
from __future__ import annotations

import asyncio
import copy
import json
from collections import deque

import httpx


def ndr(i: int) -> dict:
    return {
        "ndr_id": f"NDR{i}", "awb": f"AWB{i}", "brand": "Plum",
        "reason_code": "CUSTOMER_NOT_REACHABLE", "courier_remark": "No answer",
        "attempt_no": 1, "attempted_at": "2026-12-18T13:23:44.600Z",
        "payment_mode": "COD", "cod_amount": 399,
        "customer": {"name": "Test Person", "phone": "9000000000", "preferred_language": None},
        "address": {"line1": "1, Test Road", "city": "Mumbai", "pincode": "400013"},
        "items": [{"sku": "SKU1", "name": "Kurta", "qty": 1}],
    }


class FakeTMS(httpx.AsyncBaseTransport):
    def __init__(self, ndr_count: int = 0):
        self.ndrs = [ndr(i) for i in range(ndr_count)]
        self.faults: deque[str] = deque()  # one entry is used per request
        self.requests: list[httpx.Request] = []
        self.applied: list[tuple[str, dict]] = []
        self.shipments: dict[str, dict] = {}
        self._by_key: dict[str, dict] = {}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        await asyncio.sleep(0)  # let other tasks run, as a real network call does
        fault = self.faults.popleft() if self.faults else None
        if fault == "500":
            return httpx.Response(500, json={"error": "random"})
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "7"}, json={})
        if fault == "422":
            return httpx.Response(422, json={"error": {"code": "NOT_SERVICEABLE", "message": "no"}})
        body = self._handle(request)
        if fault == "lost":  # applied, but the caller never hears back
            raise httpx.ReadTimeout("lost", request=request)
        if fault == "lost_500":
            return httpx.Response(500, json={"error": "after commit"})
        if fault == "truncated":
            return httpx.Response(200, content=b'{"ok": tr')
        return httpx.Response(200, json=body)

    def _handle(self, request: httpx.Request) -> dict:
        if request.method == "GET":
            q = request.url.params
            if "/pincodes/" in request.url.path:
                code = request.url.path.rsplit("/", 1)[1]
                return {"pincode": code, "valid": len(code) == 6, "serviceable": code != "999999"}
            if request.url.path.startswith("/v1/shipments/"):
                return copy.deepcopy(self.shipment(request.url.path.rsplit("/", 1)[1]))
            page, size = int(q.get("page", 1)), int(q.get("per_page", 50))
            rows = [r for r in self.ndrs if q.get("awb") in (None, r["awb"])]
            more = page * size < len(rows)
            return {"data": rows[(page - 1) * size: page * size], "page": page, "per_page": size,
                    "total": len(rows), "next_page": page + 1 if more else None}
        if request.url.path == "/v1/sandbox/ndr":
            body, row = json.loads(request.content), ndr(len(self.ndrs))
            row["reason_code"] = body["reason_code"]
            row["customer"]["preferred_language"] = body["language"]
            self.ndrs.append(row)
            return row
        key = request.headers.get("Idempotency-Key")
        if key in self._by_key:
            return self._by_key[key]
        _, _, _, awb, action = request.url.path.split("/")
        body = json.loads(request.content)
        self.applied.append((request.url.path, body))
        state = self.shipment(awb)
        if action == "reattempt":
            state["status"] = "REATTEMPT_SCHEDULED"
            state["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
        elif action == "address":
            state["address"] = body
        elif action == "payment-mode":
            state["payment_mode"] = "PREPAID_PENDING"
            state["payment_link"] = f"https://pay.test/{awb}"
        elif action == "rto":
            state["status"] = "RTO_CONFIRMED"
        elif action == "opt-out":
            state["opted_out"] = True
        result = copy.deepcopy(state)
        if key:
            self._by_key[key] = result
        return result

    def shipment(self, awb):
        return self.shipments.setdefault(awb, {
            "awb": awb, "status": "NDR", "next_attempt": None, "payment_mode": "COD",
            "address": {"line1": "1, Test Road", "city": "Mumbai", "pincode": "400013"},
            "payment_link": None, "opted_out": False,
        })
