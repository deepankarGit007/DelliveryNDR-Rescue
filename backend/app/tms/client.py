from __future__ import annotations

import asyncio
import logging
import random
from datetime import date, datetime, timedelta
from typing import Any, AsyncIterator, Awaitable, Callable, Optional, TypeVar
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, ValidationError

from .errors import TMSMismatch, TMSRejected, TMSUnavailable
from .models import NDR, NDRPage, PincodeCheck, Shipment, Slot
from .ratelimit import RateLimiter, limiter_for

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
MAX_DAYS_AHEAD = 3
RETRY_4XX = {408, 425}  # the server asks for the same request again
Model = TypeVar("Model", bound=BaseModel)


def today_ist() -> date:
    return datetime.now(IST).date()


class TMSClient:
    """Client for the Dellivery TMS.

    Every write needs an `idempotency_key`. The caller saves the key before
    calling and reuses it for that action, including after a restart. The TMS
    ignores repeats of a key, so a retry after a lost response cannot book twice.
    A changed action (say, another date) needs a new key: the TMS would answer
    200 to the old one and keep the old booking. Writes check for that and raise
    TMSMismatch.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        limiter: Optional[RateLimiter] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 10.0,
        max_attempts: int = 6,
        max_throttles: int = 3,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        today: Callable[[], date] = today_ist,
    ):
        self._limiter = limiter or limiter_for(base_url, api_key)
        self._max_attempts, self._max_throttles = max_attempts, max_throttles
        self._sleep, self._today = sleep, today
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )

    async def __aenter__(self) -> "TMSClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- reads ---

    async def list_ndrs(
        self, status: str = "open", page: int = 1, per_page: int = 50, *, background: bool = False
    ) -> NDRPage:
        params = {"status": status, "page": page, "per_page": per_page}
        return _ndr_page(
            await self._request("GET", "/v1/ndr", "list_ndrs", params=params, background=background)
        )

    async def iter_ndrs(self, status: str = "open", per_page: int = 50) -> AsyncIterator[NDR]:
        """Every NDR across all pages, as a background job.

        NDRs that close mid-scan can shift later pages, so an item may be missed
        or repeated. Repeats are dropped here; the next poll finds missed ones.
        """
        seen: set[str] = set()
        page: Optional[int] = 1
        while page is not None:
            result = await self.list_ndrs(status, page, per_page, background=True)
            for ndr in result.data:
                if ndr.ndr_id not in seen:
                    seen.add(ndr.ndr_id)
                    yield ndr
            page = result.next_page

    async def get_ndr(self, awb: str) -> Optional[NDR]:
        body = await self._request("GET", "/v1/ndr", "get_ndr", params={"awb": awb})
        rows = _ndr_page(body).data
        return next((row for row in rows if row.awb == awb), None)

    async def get_shipment(self, awb: str, *, background: bool = False) -> Shipment:
        path = f"/v1/shipments/{quote(awb, safe='')}"
        return _parse(Shipment, await self._request("GET", path, "get_shipment", background=background), "get_shipment")

    async def check_pincode(self, pincode: str) -> PincodeCheck:
        path = f"/v1/pincodes/{quote(pincode, safe='')}"
        return _parse(PincodeCheck, await self._request("GET", path, "check_pincode"), "check_pincode")

    async def create_test_ndr(self, reason_code: str, language: str) -> NDR:
        """Sandbox only. A lost reply can leave an extra test NDR behind, which is harmless."""
        body = {"reason_code": reason_code, "language": language, "customer_name": "Test Customer"}
        return _parse(NDR, await self._request("POST", "/v1/sandbox/ndr", "create_test_ndr", json=body), "create_test_ndr")

    # --- writes ---

    async def schedule_reattempt(
        self, awb: str, day: date, slot: Slot, note: str = "", *, idempotency_key: str
    ) -> Shipment:
        today = self._today()
        if not today <= day <= today + timedelta(days=MAX_DAYS_AHEAD):
            raise ValueError("re-attempt must be between today and 3 days ahead")
        if day.weekday() == 6:
            raise ValueError("no re-attempts on Sunday")
        body = {"date": day.isoformat(), "slot": Slot(slot).value, "note": note}
        result = await self._write(awb, "reattempt", body, idempotency_key)
        booked = result.next_attempt
        _confirm(booked is not None and (booked.date, booked.slot) == (day, Slot(slot)), "reattempt")
        return result

    async def update_address(
        self, awb: str, *, line1: str, landmark: str, city: str, pincode: str, idempotency_key: str
    ) -> Shipment:
        """Does not book a re-attempt: the shipment stays in NDR until one is scheduled."""
        body = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}
        result = await self._write(awb, "address", body, idempotency_key)
        saved = result.address
        _confirm((saved.line1.strip(), saved.pincode) == (line1.strip(), pincode), "address")
        return result

    async def switch_to_prepaid(self, awb: str, *, idempotency_key: str) -> Shipment:
        """The TMS sends the payment link. Does not book a re-attempt."""
        result = await self._write(awb, "payment-mode", {"mode": "prepaid"}, idempotency_key)
        _confirm(result.payment_mode.startswith("PREPAID"), "payment-mode")
        return result

    async def start_rto(self, awb: str, reason: str, *, idempotency_key: str) -> Shipment:
        result = await self._write(awb, "rto", {"reason": reason}, idempotency_key)
        _confirm(result.status.startswith("RTO"), "rto")
        return result

    async def opt_out(self, awb: str, *, idempotency_key: str) -> Shipment:
        result = await self._write(awb, "opt-out", {}, idempotency_key)
        _confirm(result.opted_out, "opt-out")
        return result

    async def _write(self, awb: str, action: str, body: dict[str, Any], key: str) -> Shipment:
        if not key:
            raise ValueError("idempotency_key is required for every write")
        path = f"/v1/shipments/{quote(awb, safe='')}/{action}"
        headers = {"Idempotency-Key": key}
        reply = await self._request("POST", path, action, json=body, headers=headers)
        return _parse(Shipment, reply, action)

    # --- transport ---

    async def _request(
        self, method: str, path: str, name: str, *, background: bool = False, **kwargs: Any
    ) -> dict[str, Any]:
        """Send with retries. Only `name` is logged: paths and bodies hold customer data."""
        failures = throttles = 0
        while True:
            await self._limiter.acquire(background)
            try:
                response = await self._http.request(method, path, **kwargs)
            except httpx.RequestError as exc:
                problem = type(exc).__name__
            else:
                if response.status_code == 429:
                    throttles += 1
                    if throttles > self._max_throttles:
                        raise TMSUnavailable(f"{name}: still rate limited")
                    self._limiter.pause(_retry_after(response))
                    log.warning("tms %s rate limited", name)
                    continue
                if 400 <= response.status_code < 500 and response.status_code not in RETRY_4XX:
                    raise TMSRejected(response.status_code, _json_or_none(response))
                body = _json_or_none(response)
                if response.is_success and isinstance(body, dict):
                    return body
                problem = f"HTTP {response.status_code}"

            failures += 1
            log.warning("tms %s failed: %s (%d/%d)", name, problem, failures, self._max_attempts)
            if failures >= self._max_attempts:
                raise TMSUnavailable(f"{name}: failed {failures} times, last: {problem}")
            ceiling = min(8.0, 0.5 * 2 ** (failures - 1))
            await self._sleep(random.uniform(ceiling / 2, ceiling))


def _parse(model: type[Model], body: dict[str, Any], name: str) -> Model:
    try:
        return model.model_validate(body)
    except ValidationError:
        # "from None" because the original error quotes customer data.
        raise TMSUnavailable(f"{name}: reply has an unexpected shape") from None


def _ndr_page(body: dict[str, Any]) -> NDRPage:
    """One unreadable NDR must not hide the rest of the feed."""
    rows = []
    for row in body.get("data") or []:
        try:
            rows.append(NDR.model_validate(row))
        except ValidationError:
            ndr_id = row.get("ndr_id") if isinstance(row, dict) else None
            log.error("tms skipped unreadable NDR %s", ndr_id)
    return _parse(NDRPage, {**body, "data": rows}, "list_ndrs")


def _confirm(ok: bool, action: str) -> None:
    if not ok:
        raise TMSMismatch(f"{action}: the TMS did not apply this request")


def _retry_after(response: httpx.Response) -> float:
    try:
        return min(max(float(response.headers["Retry-After"]), 1.0), 60.0)
    except (KeyError, ValueError):
        return 5.0


def _json_or_none(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None
