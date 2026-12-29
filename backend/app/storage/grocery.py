"""grocery.md: the shopping list, and what the person has told Elsa about suggestions.

    # Groceries
    - g-a1b2 | item | Mjölk | 2 | open | weekly, last bought 21 Dec
    - g-c3d4 | item | Ris | 1 | done | added by you
    - g-e5f6 | skip | Bananer | 2027-01-20
    - g-0a1b | never | Burger slices
    - g-2c3d | always | Mjölk | weekly

`item` is a line of the list (open, or done once bought). The other kinds are feedback that
shapes the next proposal: `skip` hides a product until a date, `never` hides it for good,
`always` keeps it on every list at a rhythm (weekly, biweekly, monthly). Bad lines become
warnings and are never dropped, like every other data file.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel

from app.storage.models import ParseWarning
from app.storage.parsers import ParseResult, parse_date

HEADER = "# Groceries"
ID = re.compile(r"^g-[0-9a-f]{4}$")
CADENCES = {"weekly": 7, "biweekly": 14, "monthly": 30}


class GroceryEntry(BaseModel):
    id: str
    kind: Literal["item", "skip", "never", "always"]
    name: str
    qty: Decimal = Decimal(1)  # item
    status: Literal["open", "done"] = "open"  # item
    note: str = ""  # item: why it is on the list
    until: date | None = None  # skip
    cadence: str = ""  # always


def _entry(fields: list[str]) -> GroceryEntry:
    entry_id, kind = fields[0], fields[1]
    if not ID.match(entry_id):
        raise ValueError(f"bad id '{entry_id}', expected g- and 4 hex characters")
    rest = fields[2:]
    if kind == "item":
        if len(rest) < 3:
            raise ValueError("an item needs 'name | quantity | open or done'")
        name, qty, status = rest[0], rest[1], rest[2]
        try:
            amount = Decimal(qty)
        except InvalidOperation:
            raise ValueError(f"bad quantity '{qty}'") from None
        if not amount.is_finite() or amount <= 0 or status not in ("open", "done") or not name:
            raise ValueError("an item needs a name, a quantity above 0 and 'open' or 'done'")
        return GroceryEntry(id=entry_id, kind="item", name=name, qty=amount, status=status,
                            note=rest[3] if len(rest) > 3 else "")  # fmt: skip
    if kind == "skip":
        if len(rest) < 2 or not rest[0]:
            raise ValueError("skip needs 'name | date'")
        return GroceryEntry(id=entry_id, kind="skip", name=rest[0], until=parse_date(rest[1]))
    if kind == "never":
        if not rest or not rest[0]:
            raise ValueError("never needs a name")
        return GroceryEntry(id=entry_id, kind="never", name=rest[0])
    if kind == "always":
        if len(rest) < 2 or rest[1] not in CADENCES or not rest[0]:
            raise ValueError("always needs 'name | weekly, biweekly or monthly'")
        return GroceryEntry(id=entry_id, kind="always", name=rest[0], cadence=rest[1])
    raise ValueError(f"unknown kind '{kind}' (item, skip, never or always)")


def parse_grocery(text: str) -> ParseResult[GroceryEntry]:
    result: ParseResult[GroceryEntry] = ParseResult()
    seen: set[str] = set()
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        def warn(why: str, n: int = n, raw: str = raw) -> None:
            result.warnings.append(ParseWarning(file="grocery.md", line_no=n, text=raw, reason=why))

        if not line.startswith("- "):
            warn("not an entry line (entries start with '- ')")
            continue
        fields = [f.strip() for f in line[2:].split("|")]
        if len(fields) < 3:
            warn(f"expected at least 3 fields, found {len(fields)}")
            continue
        try:
            entry = _entry(fields)
        except ValueError as exc:
            warn(str(exc))
            continue
        if entry.id in seen:
            warn(f"duplicate id '{entry.id}'")
            continue
        seen.add(entry.id)
        result.items.append(entry)
    return result


def _num(d: Decimal) -> str:
    return format(d.normalize(), "f")


def render_entry(e: GroceryEntry) -> str:
    if e.kind == "item":
        line = f"- {e.id} | item | {e.name} | {_num(e.qty)} | {e.status} | {e.note}"
    elif e.kind == "skip":
        line = f"- {e.id} | skip | {e.name} | {e.until.isoformat() if e.until else ''}"
    elif e.kind == "never":
        line = f"- {e.id} | never | {e.name}"
    else:
        line = f"- {e.id} | always | {e.name} | {e.cadence}"
    return line.rstrip(" |")
