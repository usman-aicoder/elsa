"""Finding the one item a change or delete sentence means, and what it should become.

Pure reading of the stored data (no writes): the card shows the result, and only the tap on
Yes changes anything (through the same Actions the pages use). When the sentence does not name
exactly one item, Misunderstood carries what to tell the user, and nothing is proposed.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

from app.ai.change_words import ChangeIntent
from app.ai.when import resolve
from app.storage.models import Event, Expense, Note, Reminder
from app.storage.store import DataStore

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
KIND_NAMES = {"event": "event", "reminder": "reminder", "expense": "expense", "note": "note"}


class Misunderstood(Exception):
    """The sentence names no item, or several, or something chat cannot change."""


@dataclass
class Hit:
    kind: str  # event, reminder, expense, note
    item: Event | Reminder | Expense | Note


# --- words for dates and times ----------------------------------------------------------------


def at_time(t: time | None) -> str:
    return f" at {t.strftime('%H:%M')}" if t else ""


def describe_when(d: date | None, start: time | None, end: time | None) -> str:
    """Like ' on Fri 30 Oct at 09:00–10:00' (no leading zero on the day, on any OS)."""
    if d is None:
        return at_time(start)
    span = f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}" if start and end else None
    when = f" at {span}" if span else at_time(start)
    return f" on {d.strftime('%a')} {d.day} {d.strftime('%b')}{when}"


def _short(text: str, n: int = 60) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _money(amount: Decimal, currency: str) -> str:
    number = amount if amount != amount.to_integral() else amount.to_integral()
    return f"{number} {currency}"


def label(hit: Hit) -> str:
    """The item as the card names it, so the person can tell it is the right one."""
    x = hit.item
    if isinstance(x, Event):
        return f"“{x.title}”{describe_when(x.date, x.start, x.end)}"
    if isinstance(x, Reminder):
        if x.kind == "daily":
            when = f" every day{at_time(x.time)}"
        elif x.kind == "weekly":
            when = f" every {DAY_NAMES[x.weekday or 0]}{at_time(x.time)}"
        else:
            when = describe_when(x.date, x.time, None)
        return f"the reminder “{_short(x.text)}”{when}"
    if isinstance(x, Expense):
        note = f", {_short(x.note, 30)}" if x.note else ""
        return f"the expense {_money(x.amount, x.currency)} on {x.category}{note} ({x.date:%d %b})"
    return f"the note “{_short(x.text)}”"


# --- finding the item -------------------------------------------------------------------------


@dataclass
class _Candidate:
    hit: Hit
    text: str
    day: date | None
    order: tuple  # later = newer, for "the last expense"
    live: bool  # still ahead (event) or open (reminder): preferred when several match


def _candidates(store: DataStore, kind: str | None, today: date) -> list[_Candidate]:
    out: list[_Candidate] = []
    if kind in (None, "event"):
        for i, e in enumerate(store.events()):
            text = f"{e.title} {e.place} {' '.join(e.people)}"
            out.append(_Candidate(Hit("event", e), text, e.date, (e.date, i), e.date >= today))
    if kind in (None, "reminder"):
        for i, r in enumerate(store.reminders().items):
            out.append(
                _Candidate(
                    Hit("reminder", r), r.text, r.date, (r.date or today, i), r.done_on is None
                )
            )
    if kind in (None, "expense"):
        for i, x in enumerate(store.expenses().items):
            text = f"{x.category} {x.note} {x.amount}"
            out.append(_Candidate(Hit("expense", x), text, x.date, (x.date, i), True))
    if kind in (None, "note"):
        for i, n in enumerate(store.notes().items):
            out.append(
                _Candidate(Hit("note", n), n.text, n.created.date(), (n.created.date(), i), True)
            )
    return out


def _says(text: str, word: str) -> bool:
    """The item's text has the word (a plural, or a typo like "chritmas", is close enough)."""
    low = text.casefold()
    if word in low or (word.endswith("s") and word[:-1] in low and len(word) > 3):
        return True
    return len(word) >= 5 and any(
        SequenceMatcher(None, word, w).ratio() >= 0.85 for w in re.findall(r"\w+", low)
    )


def find(store: DataStore, intent: ChangeIntent, today: date, google=None) -> Hit:
    if intent.everything:
        raise Misunderstood(
            "I change one thing at a time. Say which one, like “delete the dentist event”."
        )
    if not intent.words and not intent.last and intent.day is None:
        raise Misunderstood(
            "Which one? Say its name, like “delete the dentist event” or “delete my last expense”."
        )
    pool = _candidates(store, intent.kind, today)
    if intent.last and not intent.kind and not intent.words:
        raise Misunderstood("The last what? Say “the last expense” or “the last note”.")
    found = [
        c
        for c in pool
        if all(_says(c.text, w) for w in intent.words)
        and (intent.day is None or c.day == intent.day)
    ]
    if len({c.hit.kind for c in found}) > 1 and not intent.kind:
        # "dentist" is both an event and a reminder: say which kind to use
        kinds = sorted({KIND_NAMES[c.hit.kind] for c in found})
        raise Misunderstood(
            f"I found that in more than one place ({', '.join(kinds)}). "
            "Add the word, like “the dentist event” or “the dentist reminder”."
        )
    live = [c for c in found if c.live]
    if len(found) > 1 and live:
        found = live
    if intent.last and found:
        found = [max(found, key=lambda c: c.order)]
    if not found:
        what = KIND_NAMES.get(intent.kind or "", "item")
        said = " ".join(intent.words) or "that"
        raise Misunderstood(
            f"I couldn't find {'an' if what[0] in 'aeiou' else 'a'} {what} for “{said}”. "
            "Check the name, or use the app."
        )
    if len(found) > 1:
        shown = "; ".join(label(c.hit) for c in found[:4])
        more = f" and {len(found) - 4} more" if len(found) > 4 else ""
        raise Misunderstood(
            f"I found {len(found)}: {shown}{more}. Say which one, for example add its day."
        )
    hit = found[0].hit
    if isinstance(hit.item, Event) and hit.item.source == "reminder":
        raise Misunderstood("That is a reminder; say “the … reminder” to change or delete it.")
    if isinstance(hit.item, Event) and hit.item.source == "google":
        why = google.why_not_change(hit.item) if google else "That event comes from Google."
        if why:
            raise Misunderstood(why if google else why + " Change it there.")
    elif isinstance(hit.item, Event) and hit.item.source != "calendar":
        raise Misunderstood("That event comes from Circles. Change it there.")
    return hit


# --- what an edit turns the item into ---------------------------------------------------------


def _title(text: str) -> str:
    text = text.strip().strip("“”\"'")
    return text[:1].upper() + text[1:]


def _shift(old_start: time | None, old_end: time | None, new_start: time) -> time | None:
    """Keep the length of an event whose start moves."""
    if old_start is None or old_end is None:
        return None
    base = date(2000, 1, 1)
    length = datetime.combine(base, old_end) - datetime.combine(base, old_start)
    if length <= timedelta(0):
        return None
    end = datetime.combine(base, new_start) + length
    return end.time() if end.date() == base else None


def new_event(e: Event, intent: ChangeIntent, today: date) -> dict:
    w = resolve(intent.new, today)
    if intent.verb == "rename" or (w.date is None and w.time is None):
        title = _title(intent.new)
        if not title:
            raise Misunderstood("Change it to what? Say a new time or name.")
        return dict(date=e.date, all_day=e.all_day, start=e.start, end=e.end, title=title,
                    place=e.place)  # fmt: skip
    start = w.time or e.start
    if w.time:
        end = w.end or _shift(e.start, e.end, w.time)
    else:
        end = e.end
    return dict(date=w.date or e.date, all_day=start is None, start=start, end=end, title=e.title,
                place=e.place)  # fmt: skip


def new_reminder(r: Reminder, intent: ChangeIntent, today: date) -> dict:
    w = resolve(intent.new, today)
    same = dict(kind=r.kind, date=r.date, weekday=r.weekday, time=r.time, text=r.text)
    if intent.verb == "rename" or (w.date is None and w.time is None and not w.repeat):
        text = _title(intent.new)
        if not text:
            raise Misunderstood("Change it to what? Say a new time or text.")
        return {**same, "text": text}
    if w.repeat == "daily":
        return {**same, "kind": "daily", "date": None, "weekday": None,
                "time": w.time or r.time}  # fmt: skip
    if w.repeat == "weekly":
        return {**same, "kind": "weekly", "date": None, "weekday": w.weekday,
                "time": w.time or r.time}  # fmt: skip
    if r.kind == "once" or w.date:
        day = w.date or r.date or today
        return {**same, "kind": "once", "date": day, "weekday": None, "time": w.time or r.time}
    return {**same, "time": w.time or r.time}


def new_expense(x: Expense, intent: ChangeIntent, categories: list[str], today: date) -> dict:
    text = intent.new.casefold()
    values = dict(date=x.date, amount=x.amount, category=x.category, note=x.note)
    changed = False
    if m := re.search(r"\d+(?:[.,]\d+)?", text):
        values["amount"] = Decimal(m.group(0).replace(",", ".")).quantize(Decimal("0.01"))
        changed = True
        text = text.replace(m.group(0), " ")
    for c in categories:
        if re.search(rf"\b{re.escape(c.casefold())}\b", text):
            values["category"], changed = c, True
            text = re.sub(rf"\b{re.escape(c.casefold())}\b", " ", text)
            break
    w = resolve(text, today)
    if w.date:
        values["date"], changed = w.date, True
    if not changed:
        raise Misunderstood(
            "Change it to what? Say an amount or a category, like “change the last expense to 300”."
        )
    return values


def new_values(hit: Hit, intent: ChangeIntent, categories: list[str], today: date) -> dict:
    if not intent.new:
        raise Misunderstood(
            "Change it to what? For example “move the dentist to 10:30” or "
            "“change the last expense to 300”."
        )
    if hit.kind == "event":
        return new_event(hit.item, intent, today)
    if hit.kind == "reminder":
        return new_reminder(hit.item, intent, today)
    if hit.kind == "expense":
        return new_expense(hit.item, intent, categories, today)
    raise Misunderstood("A note can't be changed from chat. Delete it and add a new one.")
