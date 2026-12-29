"""What forms (and later Needle) may send. Validation errors become clear 422 messages."""

from datetime import date as Date
from datetime import time as Time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_AMOUNT = Decimal("1000000")


def _clean(value: str, field: str, allow_pipe: bool = False) -> str:
    value = value.strip()
    if "\n" in value or "\r" in value:
        raise ValueError(f"{field} must be a single line")
    if not allow_pipe and "|" in value:
        raise ValueError(f"{field} must not contain '|'")
    return value


class EventIn(BaseModel):
    date: Date
    all_day: bool = False
    start: Time | None = None
    end: Time | None = None
    title: str = Field(max_length=100)
    place: str = Field("", max_length=100)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = _clean(v, "title")
        if not v:
            raise ValueError("title is required")
        return v

    @field_validator("place")
    @classmethod
    def _place(cls, v: str) -> str:
        return _clean(v, "place")

    @model_validator(mode="after")
    def _times(self) -> "EventIn":
        if self.all_day:
            self.start = self.end = None
        elif self.start is None:
            raise ValueError("start time is required unless the event is all day")
        elif self.end is not None and self.end <= self.start:
            raise ValueError("end time must be after start time")
        return self


class ReminderIn(BaseModel):
    kind: Literal["once", "daily", "weekly"]
    date: Date | None = None
    weekday: int | None = Field(None, ge=0, le=6)
    time: Time | None = None
    text: str = Field(max_length=200)

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        v = _clean(v, "text", allow_pipe=True)
        if not v:
            raise ValueError("text is required")
        return v

    @model_validator(mode="after")
    def _schedule(self) -> "ReminderIn":
        if self.kind == "once" and self.date is None:
            raise ValueError("date is required for a one-off reminder")
        if self.kind in ("daily", "weekly") and self.time is None:
            raise ValueError(f"time is required for a {self.kind} reminder")
        if self.kind == "weekly" and self.weekday is None:
            raise ValueError("weekday is required for a weekly reminder")
        if self.kind != "once":
            self.date = None
        if self.kind != "weekly":
            self.weekday = None
        return self


class ExpenseIn(BaseModel):
    date: Date
    amount: Decimal = Field(gt=0, le=MAX_AMOUNT)
    category: str = Field(max_length=40)
    note: str = Field("", max_length=100)

    @field_validator("amount")
    @classmethod
    def _amount(cls, v: Decimal) -> Decimal:
        if v.as_tuple().exponent < -2:
            raise ValueError("amount can have at most 2 decimals")
        return v

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        v = _clean(v, "category").lower()
        if not v:
            raise ValueError("category is required")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        return _clean(v, "note", allow_pipe=True)


class NoteIn(BaseModel):
    text: str = Field(max_length=500)

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        v = _clean(v, "text", allow_pipe=True)
        if not v:
            raise ValueError("text is required")
        return v
