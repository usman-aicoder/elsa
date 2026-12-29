"""receipts.md: what was bought, item by item, beside the totals in expenses.md.

    # Receipts
    - b-a1b2 | 2026-12-20 | 234.34 | SEK | ICA Maxi | receipts/2026/12/b-a1b2.jpg | x-9f31,x-77aa
      - Mjölk Arla 1,5l | 1 | 14.90 | groceries
      - Bananer | 0.845 | 21.04 | groceries

The first line is the receipt (its photo or PDF, and the expenses it made); the indented lines
are its items. expenses.md stays the one place money is added up; this file is the detail.
Bad lines become warnings and are never dropped, like every other data file.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel

from app.storage.models import ParseWarning
from app.storage.parsers import ParseResult, parse_date

HEADER = "# Receipts"
ID = re.compile(r"^b-[0-9a-f]{4}$")


class ReceiptItem(BaseModel):
    name: str
    qty: Decimal = Decimal(1)
    amount: Decimal  # the line total (price times quantity); a discount is negative
    category: str


class Receipt(BaseModel):
    id: str
    date: date
    total: Decimal
    currency: str
    store: str
    file: str = ""  # relative to the data folder; empty for a receipt typed in by hand
    expense_ids: list[str] = []
    items: list[ReceiptItem] = []


def _decimal(text: str, what: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"bad {what} '{text}'") from None
    if not value.is_finite():
        raise ValueError(f"bad {what} '{text}'")
    return value


def _header(fields: list[str]) -> Receipt:
    entry_id, day, total, currency, store = fields[:5]
    if not ID.match(entry_id):
        raise ValueError(f"bad id '{entry_id}', expected b- and 4 hex characters")
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError(f"bad currency '{currency}'")
    file = fields[5] if len(fields) > 5 else ""
    ids = [i.strip() for i in fields[6].split(",") if i.strip()] if len(fields) > 6 else []
    return Receipt(id=entry_id, date=parse_date(day), total=_decimal(total, "total"),
                   currency=currency, store=store, file=file, expense_ids=ids)  # fmt: skip


def _item(fields: list[str]) -> ReceiptItem:
    name, qty, amount, category = fields
    if not name or not category:
        raise ValueError("an item needs a name and a category")
    return ReceiptItem(name=name, qty=_decimal(qty, "quantity"),
                       amount=_decimal(amount, "amount"), category=category)  # fmt: skip


def parse_receipts(text: str) -> ParseResult[Receipt]:
    result: ParseResult[Receipt] = ParseResult()
    current: Receipt | None = None
    seen: set[str] = set()

    def warn(n: int, raw: str, why: str) -> None:
        result.warnings.append(ParseWarning(file="receipts.md", line_no=n, text=raw, reason=why))

    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("- "):
            warn(n, raw, "not an entry line (entries start with '- ')")
            continue
        indented = raw.startswith((" ", "\t"))
        if not indented:
            fields = [f.strip() for f in line[2:].split("|", 6)]
            current = None
            if len(fields) < 5:
                warn(n, raw, f"expected at least 5 fields, found {len(fields)}")
                continue
            try:
                receipt = _header(fields)
            except ValueError as exc:
                warn(n, raw, str(exc))
                continue
            if receipt.id in seen:
                warn(n, raw, f"duplicate id '{receipt.id}'")
                continue
            seen.add(receipt.id)
            result.items.append(receipt)
            current = receipt
            continue
        if current is None:
            warn(n, raw, "an item line with no receipt above it")
            continue
        fields = [f.strip() for f in line[2:].rsplit("|", 3)]
        if len(fields) != 4:
            warn(n, raw, "expected 'name | quantity | amount | category'")
            continue
        try:
            current.items.append(_item(fields))
        except ValueError as exc:
            warn(n, raw, str(exc))
    return result


def _num(d: Decimal) -> str:
    return format(d.normalize(), "f")


def render_receipt(r: Receipt) -> list[str]:
    """The receipt's lines for the file: the header, then one indented line per item."""
    total = r.total.quantize(Decimal("0.01"))
    head = f"- {r.id} | {r.date.isoformat()} | {total} | {r.currency} | {r.store}"
    head += f" | {r.file} | {','.join(r.expense_ids)}"
    lines = [head.rstrip()]
    for i in r.items:
        amount = i.amount.quantize(Decimal("0.01"))
        lines.append(f"  - {i.name} | {_num(i.qty)} | {amount} | {i.category}")
    return lines


def remove_receipt(lines: list[str], receipt_id: str) -> list[str]:
    """Without the receipt's header line and the item lines under it."""
    out: list[str] = []
    skipping = False
    for line in lines:
        if line.startswith(f"- {receipt_id} ") or line.strip() == f"- {receipt_id}":
            skipping = True
            continue
        if skipping and line.startswith((" ", "\t")):
            continue
        skipping = False
        out.append(line)
    return out
