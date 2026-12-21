from __future__ import annotations

import datetime as dt
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Slot(str, Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"


# repr=False keeps customer data out of logs and tracebacks.
class Customer(BaseModel):
    name: str = Field(repr=False)
    phone: str = Field(repr=False)
    preferred_language: Optional[str] = None


class Address(BaseModel):
    line1: str = Field(repr=False)
    landmark: Optional[str] = Field(default=None, repr=False)
    city: str
    pincode: str = Field(repr=False)


class Item(BaseModel):
    sku: str
    name: str
    qty: int


class NDR(BaseModel):
    ndr_id: str
    awb: str
    brand: str
    reason_code: str
    courier_remark: Optional[str] = None
    attempt_no: int
    attempted_at: datetime
    payment_mode: str
    cod_amount: float
    customer: Customer
    address: Address
    items: list[Item] = []
    status: Optional[str] = None  # open or closed; only sent when asking by AWB


class NDRPage(BaseModel):
    data: list[NDR]
    page: int
    per_page: int
    total: int
    next_page: Optional[int] = None


class Attempt(BaseModel):
    date: dt.date
    slot: Slot


class TimelineEvent(BaseModel):
    at: datetime
    event: str
    detail: str = Field(default="", repr=False)  # can hold an address


class Shipment(BaseModel):
    awb: str
    status: str
    payment_mode: str
    address: Address
    next_attempt: Optional[Attempt] = None
    payment_link: Optional[str] = None
    opted_out: bool = False
    timeline: list[TimelineEvent] = []  # empty in replies to writes


class PincodeCheck(BaseModel):
    pincode: str = Field(repr=False)
    valid: bool
    serviceable: bool
