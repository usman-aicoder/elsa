"""Receipts: a photo or PDF in, a card to check, expenses and receipts.md out.

    scan()    reads the file (a PDF's text, or OCR on the Pi, or the frontier model if it is
              switched on) and proposes a Draft. Nothing is saved but the file, in a pending
              folder that is emptied after a day.
    commit()  the person's checked version: one expense for the receipt, or one per category,
              made through the same Actions as every other expense, plus the item lines in
              receipts.md and the photo moved next to them.

The reading is only ever a proposal; the totals in expenses.md come from what was confirmed.
"""

import asyncio
import logging
import re
import secrets
import time
from collections.abc import Callable
from datetime import date, datetime
from datetime import date as Date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ai import receipt_reader as reader
from app.integrations.frontier import Frontier, FrontierError
from app.integrations.ocr import Ocr, OcrError
from app.services.actions import Actions, Invalid, NotFound
from app.services.inputs import ExpenseIn
from app.storage import writer
from app.storage.models import Expense
from app.storage.receipts import HEADER, Receipt, ReceiptItem, remove_receipt, render_receipt
from app.storage.store import DataStore

log = logging.getLogger(__name__)

MAX_BYTES = 12 * 1024 * 1024
PENDING_SECONDS = 24 * 3600
DRAFT_ID = re.compile(r"^d-[0-9a-f]{12}$")
MAX_ITEMS = 100


class Rejected(ValueError):
    """The upload cannot be used; the message is shown as it is."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


class DraftItem(BaseModel):
    name: str
    qty: Decimal
    amount: Decimal
    category: str


class Draft(BaseModel):
    draft_id: str
    store: str
    date: Date
    total: Decimal
    currency: str
    items: list[DraftItem]
    warnings: list[str]
    method: Literal["pdf-text", "ocr", "frontier"]
    file_kind: Literal["image", "pdf"]
    text: str  # what was read, so a bad result can be understood (first 3000 characters)


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    qty: Decimal = Field(default=Decimal(1), gt=0, le=100000)
    amount: Decimal = Field(ge=-1_000_000, le=1_000_000)
    category: str = Field(min_length=1, max_length=40)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.replace("|", " ").split())
        if not v:
            raise ValueError("an item needs a name")
        return v

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        return v.strip().lower()


class CommitIn(BaseModel):
    draft_id: str | None = None  # None: a receipt typed in by hand, with no photo
    date: Date
    store: str = Field("", max_length=50)
    total: Decimal = Field(gt=0, le=1_000_000)
    split: bool = False  # one expense per category (else one for the whole receipt)
    category: str = Field("", max_length=40)  # the one category when not split
    # Attach to an expense that already exists (it is not changed, no new expense is made)
    expense_id: str | None = Field(default=None, pattern=r"^x-[0-9a-f]{4}$")
    replace: bool = False  # that expense has a receipt: swap it for this one
    items: list[ItemIn] = Field(default_factory=list, max_length=MAX_ITEMS)

    @field_validator("store")
    @classmethod
    def _store(cls, v: str) -> str:
        return " ".join(v.replace("|", " ").split())


class Committed(BaseModel):
    receipt: Receipt
    expenses: list[Expense]


class ReceiptsStatus(BaseModel):
    photos: bool  # Tesseract is installed
    pdf: bool
    languages: list[str]
    frontier: bool  # the frontier model reads receipts (switched on in Settings)
    frontier_ready: bool  # a key is saved: one receipt can be read again by it


def _sniff(data: bytes) -> tuple[str, str]:
    """(kind, extension) from the first bytes, not from what the browser says."""
    if data.startswith(b"%PDF-"):
        return "pdf", "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "webp"
    raise Rejected("That file is not a photo (JPEG, PNG, WebP) or a PDF.", 415)


class ReceiptService:
    def __init__(
        self,
        store: DataStore,
        actions: Actions,
        ocr: Ocr,
        frontier: Frontier | None,
        data_dir: Path,
        currency: str,
        clock: Callable[[], datetime],
    ):
        self.store, self.actions, self.ocr, self.frontier = store, actions, ocr, frontier
        self.root = data_dir / "receipts"
        self.currency, self.clock = currency, clock
        # Called with the saved Receipt (the grocery list ticks off what it bought)
        self.after_save: list[Callable[[Receipt], None]] = []
        self.after_delete: list[Callable[[Receipt], None]] = []  # a receipt was removed
        self._one_at_a_time = asyncio.Lock()  # a Pi with 2 GB reads one receipt at a time

    # -- status ------------------------------------------------------------------------------

    def status(self) -> ReceiptsStatus:
        langs = self.ocr.installed_languages()
        return ReceiptsStatus(
            photos=bool(langs), pdf=self.ocr.can_read_pdf(), languages=langs,
            frontier=bool(self.frontier and self.frontier.receipts_on),
            frontier_ready=bool(self.frontier and self.frontier.has_key),
        )  # fmt: skip

    # -- reading -----------------------------------------------------------------------------

    def _pending(self) -> Path:
        return self.root / "pending"

    def _tidy_pending(self) -> None:
        cutoff = time.time() - PENDING_SECONDS
        for f in self._pending().glob("d-*"):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
            except OSError:
                pass

    def _categories(self) -> list[str]:
        return self.store.preferences()[0].expense_categories

    def _memory(self) -> dict[str, str]:
        past = [(i.name, i.category) for r in self.store.receipts().items for i in r.items]
        return reader.learn(past)

    async def scan(
        self, data: bytes, *, frontier: bool | None = None, draft_id: str | None = None
    ) -> Draft:
        """`frontier`: True to read with the frontier model for this one receipt (whatever the
        switch says), None to follow the switch. `draft_id`: read a waiting file again."""
        if len(data) > MAX_BYTES:
            raise Rejected("That file is larger than 12 MB.", 413)
        kind, ext = _sniff(data)
        self._pending().mkdir(parents=True, exist_ok=True)
        self._tidy_pending()
        today = self.clock().date()
        categories = self._categories()
        async with self._one_at_a_time:
            use_frontier = bool(
                self.frontier and (self.frontier.receipts_on if frontier is None else frontier)
            )
            if use_frontier:
                parsed, text, kept, ext = await self._read_with_frontier(
                    data, kind, ext, categories
                )
                method = "frontier"
            else:
                try:
                    if kind == "pdf":
                        text, was_ocr = await asyncio.to_thread(self.ocr.read_pdf, data)
                        method, kept = ("ocr" if was_ocr else "pdf-text"), data
                    else:
                        kept = await asyncio.to_thread(self.ocr.tidy, data)
                        ext = "jpg"
                        text = await asyncio.to_thread(self.ocr.read_photo, data)  # the original
                        method = "ocr"
                except OcrError as exc:
                    raise Rejected(str(exc), 503) from exc
                parsed = reader.parse(text, today, self.currency)
        reader.categorize(parsed, categories, self._memory(), default=self._default(categories))
        draft_id = draft_id or "d-" + secrets.token_hex(6)
        for old in self._pending().glob(f"{draft_id}.*"):
            old.unlink(missing_ok=True)  # a re-read replaces what was waiting
        (self._pending() / f"{draft_id}.{ext}").write_bytes(kept)
        spent = sum((i.amount for i in parsed.items), Decimal(0))
        draft = Draft(
            draft_id=draft_id,
            store=parsed.store,
            date=parsed.day or today,
            total=parsed.total if parsed.total is not None else spent,
            currency=self.currency,
            items=[
                DraftItem(name=i.name, qty=i.qty, amount=i.amount, category=i.category)
                for i in parsed.items
            ],  # fmt: skip
            warnings=parsed.warnings,
            method=method,  # type: ignore[arg-type]
            file_kind="pdf" if kind == "pdf" else "image",
            text=text[:3000],
        )
        # kept beside the file, so a Telegram button pressed later (even after a restart)
        # saves exactly what was shown
        (self._pending() / f"{draft_id}.json").write_text(draft.model_dump_json(), "utf-8")
        return draft

    async def reread_with_frontier(self, draft_id: str) -> Draft:
        """The waiting receipt read again by the frontier model: one receipt, one button press,
        whatever the Settings switch says. Needs the key; the picture leaves the home network."""
        if not (self.frontier and self.frontier.has_key):
            raise Rejected("Add a frontier model's API key in Settings first.", 409)
        path = self.pending_file(draft_id)
        if path is None:
            raise Rejected("That receipt is no longer waiting; scan it again.", 404)
        return await self.scan(path.read_bytes(), frontier=True, draft_id=draft_id)

    def draft(self, draft_id: str) -> Draft | None:
        if not DRAFT_ID.match(draft_id):
            return None
        try:
            return Draft.model_validate_json(
                (self._pending() / f"{draft_id}.json").read_text("utf-8")
            )
        except (OSError, ValueError):
            return None

    def commit_draft(self, draft_id: str, split: bool, expense_id: str | None = None) -> Committed:
        """Save a draft as it was read (for Telegram, where the items cannot be edited), as new
        expenses or attached to one that exists."""
        draft = self.draft(draft_id)
        if draft is None:
            raise NotFound("That receipt is no longer waiting; send it again.")
        items = [ItemIn(name=i.name, qty=i.qty, amount=i.amount, category=i.category)
                 for i in draft.items]  # fmt: skip
        return self.commit(CommitIn(draft_id=draft_id, date=draft.date, store=draft.store,
                                    total=draft.total, split=split, items=items,
                                    expense_id=expense_id))  # fmt: skip

    @staticmethod
    def _default(categories: list[str]) -> str:
        return "groceries" if not categories or "groceries" in categories else categories[0]

    async def _read_with_frontier(
        self, data: bytes, kind: str, ext: str, categories: list[str]
    ) -> tuple[reader.Parsed, str, bytes, str]:
        """The frontier model reads the picture itself (switched on in Settings). A failure is
        shown, never hidden by local OCR; switching it off brings the local reading back."""
        assert self.frontier is not None
        try:
            if kind == "image":
                data, ext = await asyncio.to_thread(self.ocr.tidy, data), "jpg"
            parsed = await self.frontier.read_receipt(
                data, "application/pdf" if kind == "pdf" else "image/jpeg", categories,
                self.clock().date(), self.currency,
            )  # fmt: skip
        except FrontierError as exc:
            raise Rejected(str(exc), 502) from exc
        except OcrError as exc:
            raise Rejected(str(exc), 503) from exc
        return parsed, "", data, ext

    def pending_file(self, draft_id: str) -> Path | None:
        if not DRAFT_ID.match(draft_id):
            return None
        found = sorted(p for p in self._pending().glob(f"{draft_id}.*") if p.suffix != ".json")
        return found[0] if found else None

    # -- saving ------------------------------------------------------------------------------

    def _allowed(self, category: str) -> None:
        allowed = self._categories()
        if allowed and category not in allowed:
            raise Invalid(f"unknown category '{category}'; choose one of: {', '.join(allowed)}")

    def receipt_of(self, expense_id: str) -> Receipt | None:
        return next((r for r in self.store.receipts().items if expense_id in r.expense_ids), None)

    def attachable(self, total: Decimal, day: date, limit: int = 5) -> list[Expense]:
        """Expenses without a receipt that this one could belong to: the closest in amount
        and date, from the last two months."""
        linked = {e for r in self.store.receipts().items for e in r.expense_ids}
        recent = [
            x for x in self.store.expenses().items
            if x.id not in linked and abs((x.date - day).days) <= 60
        ]  # fmt: skip
        recent.sort(
            key=lambda x: (abs(x.amount - total) > Decimal("0.5"), abs((x.date - day).days))
        )
        return recent[:limit]

    def _attach(self, body: CommitIn) -> Committed:
        """The receipt of an expense that already exists: the expense is left as it is."""
        expense = next((x for x in self.store.expenses().items if x.id == body.expense_id), None)
        if expense is None:
            raise NotFound("That expense is gone.")
        old = self.receipt_of(expense.id)
        if old and not body.replace:
            raise Invalid("That expense already has a receipt. Replace it, or remove it first.")
        for item in body.items:
            self._allowed(item.category)
        source = None
        if body.draft_id:
            source = self.pending_file(body.draft_id)
            if source is None:
                raise NotFound("That receipt is no longer waiting; scan it again.")
        receipt_id = self._new_id()
        file = self._keep(source, receipt_id, body.date) if source else ""
        receipt = Receipt(
            id=receipt_id, date=body.date, total=body.total, currency=self.currency,
            store=body.store, file=file, expense_ids=[expense.id],
            items=[ReceiptItem(name=i.name, qty=i.qty, amount=i.amount, category=i.category)
                   for i in body.items],
        )  # fmt: skip
        self._append(receipt)
        if body.draft_id:
            self.cancel(body.draft_id)
        if old:  # the new one is saved: now the old one can go (its expenses stay)
            self.delete(old.id)
        for hook in self.after_save:
            try:
                hook(receipt)
            except Exception:
                log.exception("A step after saving a receipt failed; the receipt is saved")
        return Committed(receipt=receipt, expenses=[expense])

    def commit(self, body: CommitIn) -> Committed:
        if body.expense_id:
            return self._attach(body)
        for item in body.items:
            self._allowed(item.category)
        if not body.split and not body.items and not body.category:
            raise Invalid("choose a category for the receipt")
        pieces = self._pieces(body)
        for category, _ in pieces:
            self._allowed(category)
        source = None
        if body.draft_id:
            source = self.pending_file(body.draft_id)
            if source is None:
                raise NotFound("That receipt is no longer waiting; scan it again.")

        note = body.store or "Receipt"
        made: list[Expense] = []
        try:
            for category, amount in pieces:
                made.append(self.actions.log_expense(
                    ExpenseIn(date=body.date, amount=amount, category=category, note=note[:100])
                ))  # fmt: skip
            receipt_id = self._new_id()
            file = self._keep(source, receipt_id, body.date) if source else ""
            receipt = Receipt(
                id=receipt_id, date=body.date, total=body.total, currency=self.currency,
                store=body.store, file=file, expense_ids=[e.id for e in made],
                items=[ReceiptItem(name=i.name, qty=i.qty, amount=i.amount, category=i.category)
                       for i in body.items],
            )  # fmt: skip
            self._append(receipt)
            if body.draft_id:
                self.cancel(body.draft_id)  # the file moved; drop what is left (the draft's json)
            for hook in self.after_save:
                try:
                    hook(receipt)
                except Exception:
                    log.exception("A step after saving a receipt failed; the receipt is saved")
        except Exception:
            for e in made:  # all or nothing: no expense stays behind without its receipt
                try:
                    self.actions.delete_expense(e.id)
                except NotFound:
                    pass
            raise
        return Committed(receipt=receipt, expenses=made)

    def _pieces(self, body: CommitIn) -> list[tuple[str, Decimal]]:
        """[(category, amount)]: one for the whole receipt, or one per category."""
        two = Decimal("0.01")
        if not body.split:
            category = body.category.strip().lower()
            if not category and body.items:  # the category with the most money
                sums: dict[str, Decimal] = {}
                for i in body.items:
                    sums[i.category] = sums.get(i.category, Decimal(0)) + i.amount
                category = max(sums, key=lambda c: sums[c])
            return [(category, body.total.quantize(two))]
        if not body.items:
            raise Invalid("add the items to split the receipt by category")
        sums = {}
        for i in body.items:
            sums[i.category] = sums.get(i.category, Decimal(0)) + i.amount
        for category, amount in sums.items():
            if amount <= 0:
                raise Invalid(f"“{category}” adds up to {amount}; an expense must be above 0")
        return [(c, a.quantize(two)) for c, a in sums.items()]

    def _new_id(self) -> str:
        lines = self.store.path("receipts.md")
        existing = lines.read_text(encoding="utf-8").splitlines() if lines.exists() else []
        return writer.new_id("b", existing)

    def _keep(self, source: Path, receipt_id: str, day: date) -> str:
        folder = self.root / f"{day:%Y}" / f"{day:%m}"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{receipt_id}{source.suffix}"
        source.replace(target)
        return target.relative_to(self.root.parent).as_posix()

    def _append(self, receipt: Receipt) -> None:
        def change(lines: list[str]) -> list[str]:
            if any(writer.line_id(line) == receipt.id for line in lines):
                raise Invalid("that receipt id is taken; try again")
            return [*lines, *render_receipt(receipt)]

        writer.edit_lines(self.store.path("receipts.md"), HEADER, change)
        self.store.invalidate("receipts.md")

    # -- looking and deleting ----------------------------------------------------------------

    def recent(self, limit: int = 50) -> list[Receipt]:
        return sorted(self.store.receipts().items, key=lambda r: (r.date, r.id), reverse=True)[
            :limit
        ]

    def get(self, receipt_id: str) -> Receipt:
        for r in self.store.receipts().items:
            if r.id == receipt_id:
                return r
        raise NotFound(f"receipt '{receipt_id}' not found")

    def file_of(self, receipt: Receipt) -> Path | None:
        if not receipt.file:
            return None
        path = (self.root.parent / receipt.file).resolve()
        if self.root.resolve() not in path.parents or not path.is_file():
            return None
        return path

    def delete(self, receipt_id: str, with_expenses: bool = False) -> None:
        receipt = self.get(receipt_id)
        writer.edit_lines(self.store.path("receipts.md"), HEADER,
                          lambda ls: remove_receipt(ls, receipt_id))  # fmt: skip
        self.store.invalidate("receipts.md")
        if path := self.file_of(receipt):
            path.unlink(missing_ok=True)
        if with_expenses:
            for expense_id in receipt.expense_ids:
                try:
                    self.actions.delete_expense(expense_id)
                except NotFound:
                    pass
        for hook in self.after_delete:
            try:
                hook(receipt)
            except Exception:
                log.exception("A step after removing a receipt failed; the receipt is removed")

    def forget_expense(self, expense_id: str) -> None:
        """An expense was deleted: the receipt it came from no longer points at it. The
        receipt and its items stay (what was bought is still true)."""
        owner = next((r for r in self.store.receipts().items if expense_id in r.expense_ids), None)
        if owner is None:
            return
        left = [e for e in owner.expense_ids if e != expense_id]

        def change(lines: list[str]) -> list[str]:
            out = []
            for line in lines:
                if writer.line_id(line) == owner.id and not line.startswith((" ", "	")):
                    out.append(render_receipt(owner.model_copy(update={"expense_ids": left}))[0])
                else:
                    out.append(line)
            return out

        writer.edit_lines(self.store.path("receipts.md"), HEADER, change)
        self.store.invalidate("receipts.md")

    def cancel(self, draft_id: str) -> None:
        if path := self.pending_file(draft_id):
            path.unlink(missing_ok=True)
        if DRAFT_ID.match(draft_id):
            (self._pending() / f"{draft_id}.json").unlink(missing_ok=True)
