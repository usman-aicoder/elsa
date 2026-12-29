"""Entries as they are stored in the Markdown data files (see PROJECT.md §7)."""

from datetime import date as Date
from datetime import datetime
from datetime import time as Time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class ParseWarning(BaseModel):
    file: str
    line_no: int
    text: str
    reason: str


class Event(BaseModel):
    id: str
    date: Date
    all_day: bool
    start: Time | None = None
    end: Time | None = None
    title: str
    place: str = ""
    # Events made in Circles (CIRCLES.md §2.5) are shown in the calendar too, with who joins.
    # They live in circles.md and are edited in Circles, not through the calendar routes.
    source: Literal["calendar", "circles", "google", "reminder"] = "calendar"
    category: str = ""
    people: list[str] = []  # names
    note: str = ""


class Reminder(BaseModel):
    id: str
    kind: Literal["once", "daily", "weekly"]
    date: Date | None = None  # once
    weekday: int | None = None  # weekly: 0 = Monday
    time: Time | None = None
    done_on: Date | None = None  # None = open
    text: str


class Expense(BaseModel):
    id: str
    date: Date
    amount: Decimal
    currency: str
    category: str
    note: str = ""
    # Filled in when expenses are listed: the receipt this expense was made from (receipts.md)
    receipt_id: str | None = None


class Note(BaseModel):
    id: str
    created: datetime
    text: str


class NewsFeed(BaseModel):
    name: str
    url: str


class Preferences(BaseModel):
    expense_categories: list[str] = []
    dinner_ideas: list[str] = []
    news_feeds: list[NewsFeed] = []
    home: str = ""  # where a route starts unless told otherwise ("how do I get to ...")
