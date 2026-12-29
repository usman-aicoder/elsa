"""Chat commands: sentence -> Needle proposal -> decision -> card, result or refusal.

Writes only ever happen through confirm(), with the fields the user saw (and maybe fixed)
on the card, through the same Actions the forms use. Changing and deleting is read in code
(app.ai.change_words), matched to one real item (app.services.changes) and named on the card.
"""

import json
import logging
import re
import secrets
import threading
from datetime import date, timedelta
from datetime import date as Date
from datetime import time as Time
from decimal import Decimal, InvalidOperation
from email.utils import formataddr, parseaddr
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.ai import (
    agenda_words,
    change_words,
    crosscheck,
    food_words,
    grocery_words,
    health_words,
    help_words,
    mail_words,
    product_words,
    ranges,
    route_words,
)
from app.ai.clean import for_needle
from app.ai.decision import MAX_CALLS, Decision, Policy
from app.ai.guard import unsupported
from app.ai.model_tools import STRUCTURED, build_all_tools
from app.ai.needle_router import NeedleRouter, NeedleUnavailable
from app.ai.pipeline import after_needle
from app.ai.read_words import read_decisions
from app.ai.tools import ANY_READ, WRITE_TOOLS
from app.ai.when import resolve
from app.integrations.frontier import FrontierError
from app.integrations.google import GoogleError
from app.integrations.news import NewsItem
from app.integrations.sl import RouteError
from app.integrations.weather import Weather, WeatherService
from app.services import agenda, changes, guide
from app.services import dashboard as svc
from app.services.actions import Actions, Invalid
from app.services.changes import Hit, Misunderstood, at_time, describe_when
from app.services.food_photos import FoodDraft, PhotoProblem
from app.services.google import Mail, MailMessage
from app.services.grocery import GroceryService, GroceryState
from app.services.guide import Guide
from app.services.health import HealthProblem, HealthService, by_date, goal_text, show
from app.services.inputs import EventIn, ExpenseIn, NoteIn, ReminderIn
from app.services.products import ProductService
from app.services.routes import Routes, RouteService
from app.storage.food import Meal
from app.storage.models import Event, Expense, Reminder
from app.storage.store import DataStore
from app.timeutil import week_bounds

log = logging.getLogger(__name__)

ToolName = Literal[
    "add_event",
    "add_reminder",
    "log_expense",
    "add_note",
    "list_events",
    "expense_summary",
    "get_briefing",
    "ask_assistant",
    "web_search",
    "check_mail",
    "plan_meal",  # recognised in code, not by Needle (app.ai.food_words)
    "edit_item",  # change or delete: read in code too (app.ai.change_words)
    "delete_item",
    "product_stats",  # what was bought, counted from products.md (app.ai.product_words)
    "list_grocery",  # the shopping list and what to buy (app.ai.grocery_words), a read
    "grocery_edit",  # add, remove, never / skip / always suggest: a card
    "read_mail",  # one email, opened when asked for (app.ai.mail_words)
    "draft_mail",  # an email for Gmail's Drafts: a card, never sent
    "find_route",  # ways to get somewhere with SL (app.ai.route_words), a read
    "log_health",  # weight, sugar, calories, steps, activity (app.ai.health_words): a card
    "health_goal",  # a goal for one of those: a card
    "health_stats",  # "how many calories today?": counted in code, a read
    "guide",  # "hi Elsa", "help with expenses": what Elsa can do (app.ai.help_words)
    "estimate_meal",  # a meal's calories, estimated to check before logging: a read
]
CHANGE_TOOLS = {"edit_item", "delete_item"}

# --- what the browser receives ------------------------------------------------------------


def _when_words(label: str) -> str:
    """ "december 2026" -> "in december 2026"; "last week" stays as it is."""
    if re.fullmatch(r"[a-z]+ [0-9]{4}", label):
        return f"in {label}"
    if " – " in label:
        return f"from {label}"
    return label


class EventDraft(BaseModel):
    date: Date | None = None
    all_day: bool = False
    start: Time | None = None
    end: Time | None = None
    title: str = ""
    place: str = ""


class ReminderDraft(BaseModel):
    kind: Literal["once", "daily", "weekly"] = "once"
    date: Date | None = None
    weekday: int | None = None
    time: Time | None = None
    text: str = ""


class ExpenseDraft(BaseModel):
    date: Date | None = None
    amount: Decimal | None = None
    category: str = ""
    note: str = ""


class NoteDraft(BaseModel):
    text: str = ""


class MealDraft(BaseModel):
    date: Date
    meal: Meal
    food: str = ""


class MailDraft(BaseModel):
    """An email for Gmail's Drafts, as the card shows it (every field can be changed)."""

    to: str = ""
    name: str = ""  # who it is for, as the sentence said it
    subject: str = ""
    body: str = ""
    reply_to: str = ""  # the subject of the email this answers, when it is a reply
    written_by: Literal["qwen", "frontier", "code"] = "code"


class MailDraftIn(BaseModel):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class ChangeDraft(BaseModel):
    """Which stored item a change or delete card is about (the page shows it by name)."""

    op: Literal["edit", "delete"]
    kind: Literal["event", "reminder", "expense", "note", "receipt"]
    item: str  # how the item reads, so the person can tell it is the right one


class Refusal(BaseModel):
    type: Literal["refusal"] = "refusal"
    reason: str
    message: str


class Card(BaseModel):
    type: Literal["card"] = "card"
    tool: ToolName
    question: str
    confidence: float | None
    warnings: list[str] = []
    event: EventDraft | None = None
    reminder: ReminderDraft | None = None
    expense: ExpenseDraft | None = None
    note: NoteDraft | None = None
    meal: MealDraft | None = None
    change: ChangeDraft | None = None
    mail_draft: MailDraft | None = None
    read_args: dict[str, str] | None = None


class Result(BaseModel):
    type: Literal["result"] = "result"
    tool: ToolName
    title: str
    events: list[Event] | None = None
    summary: svc.PeriodTotal | None = None
    currency: str | None = None
    weather: Weather | None = None
    news: list[NewsItem] | None = None
    mail: Mail | None = None  # check_mail: from the copy on the Pi
    email: MailMessage | None = None  # read_mail: the one email that was asked for
    routes: Routes | None = None  # find_route: up to three ways, with their steps
    grocery: GroceryState | None = None  # list_grocery: the list and what is suggested
    message: str | None = None
    ask: str | None = None  # ask_assistant: the browser streams the answer from /api/chat
    search: str | None = None  # web_search, after its card: the browser calls /api/search
    guide: Guide | None = None  # guide: the welcome or one topic, with buttons to try
    food: FoodDraft | None = None  # estimate_meal: corrected, then logged (or cancelled)


class Saved(BaseModel):
    type: Literal["saved"] = "saved"
    tool: ToolName
    entry_id: str
    message: str


Item = Annotated[Refusal | Card | Result | Saved, Field(discriminator="type")]


class TraceCall(BaseModel):
    name: str
    arguments: dict[str, Any]


class TraceDecision(BaseModel):
    action: str
    tool: str | None
    args: dict[str, Any]
    reason: str
    warnings: list[str]


class TraceFix(BaseModel):
    tool: str
    arg: str
    before: Any
    after: Any


class Trace(BaseModel):
    """Every step from sentence to answer, so a wrong answer can be explained."""

    guard: str | None  # refused in code before Needle was asked, and why
    needle_calls: list[TraceCall]  # Needle's answer, with Needle's own tool names
    confidence: float | None
    reasoning: Any = None
    ungrounded: list[str]
    negation: bool
    policy: dict[str, float]
    decisions: list[TraceDecision]  # after the policy, with grounded arguments
    fixes: list[TraceFix]  # words put back from the sentence (app.ai.grounding)
    source: str = "code"  # who chose: code, needle or frontier


class CommandResponse(BaseModel):
    id: str
    text: str
    confidence: float | None
    latency_ms: int
    items: list[Item]
    trace: Trace
    rate: bool = False  # ask for a 👍/👎: an answer to a sentence not rated before
    note: str | None = None  # e.g. the frontier model could not be reached: code answered


class CommandIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class MealIn(BaseModel):
    date: Date
    meal: Meal
    food: str = Field(min_length=1, max_length=60)


class ConfirmIn(BaseModel):
    command_id: str
    tool: ToolName
    event: EventIn | None = None
    reminder: ReminderIn | None = None
    expense: ExpenseIn | None = None
    note: NoteIn | None = None
    meal: MealIn | None = None
    mail_draft: MailDraftIn | None = None
    read_args: dict[str, str] | None = None


class CancelIn(BaseModel):
    command_id: str
    tool: ToolName


HELP_LINE = (
    "Sorry, I couldn't work that out. Try “add dentist tomorrow at 9”, "
    "“spent 200 on groceries”, “remind me at 5pm to call Sara”, "
    "“what's on today?” or “how much did I spend this week?”. "
    "You can also use the pages above."
)

REFUSALS = {
    "no_call": HELP_LINE,
    "low_confidence": HELP_LINE,
    "negation": "Okay, I won't do that.",
    "unknown_tool": "I can't do that from chat. Use the pages above.",
    "edit_or_delete": (
        "I couldn't tell which one you mean. Try “delete the dentist event”, "
        "“move the dentist to 10:30” or “change the last expense to 300”."
    ),
    "change_failed": "I couldn't work out that change.",
    "frontier_failed": "The frontier model did not answer.",
    "meal_which": "Which dish do you want?",
    "unsure": "I am not sure I understood that. Can you say it another way?",
    "mail_failed": "I couldn't do that in Gmail.",
    "route_failed": "I couldn't find a route.",
    "health_failed": "I couldn't do that with health.",
    "mail_not_here": (
        "Gmail is not allowed in this chat. It can be switched on in Elsa → Settings → " "Telegram."
    ),
}

FAILURES = {
    "change_failed",
    "frontier_failed",
    "meal_which",
    "unsure",
    "mail_failed",
    "route_failed",
    "health_failed",
}  # the reason is in the decision's warning
MAX_LISTED = 60
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

RANGE_LABELS = {
    "today": "Today",
    "tomorrow": "Tomorrow",
    "this week": "This week",
    "next week": "Next week",
}

# --- the log ------------------------------------------------------------------------------


class CommandLog:
    """Append-only JSON lines in <data>/logs/commands.jsonl."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def append(self, record: dict) -> None:
        line = json.dumps(record, default=str, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def recent(self, limit: int) -> list[dict]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()[-limit:]
        out = []
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out


# --- the service --------------------------------------------------------------------------


class Commands:
    def __init__(
        self,
        needle: NeedleRouter,
        store: DataStore,
        actions: Actions,
        weather: WeatherService,
        log: CommandLog,
        policy: Policy,
        currency: str,
        week_start: str,
        clock,
        briefing=None,  # app.services.briefing.BriefingService (news and dinner)
        food=None,  # app.services.food.FoodService (the week plan)
        google=None,  # app.services.google.GoogleSync (the copy of Gmail)
        frontier=None,  # app.integrations.frontier.Frontier (optional, from Settings)
        grocery: GroceryService | None = None,
        products: ProductService | None = None,
        receipts=None,  # app.services.receipts.ReceiptService
        llm=None,  # app.ai.llm_adapter.LLM (Qwen): writes a draft email's words
        routes: RouteService | None = None,
        health: HealthService | None = None,
        food_photos=None,  # app.services.food_photos.FoodPhotoService: a meal's calories
        training=None,  # app.services.training.TrainingSet: examples kept for later
    ):
        self.needle, self.store, self.actions, self.weather = needle, store, actions, weather
        self.log, self.policy, self.currency, self.week_start = log, policy, currency, week_start
        self.clock = clock
        self.briefing = briefing
        self.food = food
        self.google = google
        self.frontier = frontier
        self.grocery = grocery
        self.products = products
        self.receipts = receipts
        self.llm = llm
        self.routes = routes
        self._planned: dict[str, Routes] = {}  # routes found lately, by id
        self.health = health
        self.food_photos = food_photos
        self.training = training
        self._opened: dict[str, MailMessage] = {}  # emails opened lately, by id (not saved)
        self._pending: dict[str, set[str]] = {}  # command id -> tools shown on a card
        # (command id, tool) -> (kind, id, name) of the item a change card is about. Kept here,
        # not taken from the browser: Yes changes exactly the item that was named.
        self._targets: dict[tuple[str, str], tuple[str, str, str]] = {}

    # -- sentence in -----------------------------------------------------------------------

    async def handle(
        self,
        text: str,
        mail_ok: bool = True,
        here: tuple[float, float] | None = None,
        speaker: str | None = None,
    ) -> CommandResponse:
        """`mail_ok`: may this conversation see the Gmail (a Telegram chat only when allowed).
        `here`: where the person is (a location just shared in Telegram), for routes.
        `speaker`: a Telegram chat's family member ("" when not chosen yet): health is then only
        that person's. None (the web app): the owner's, or whoever the sentence names.

        With the frontier model switched on for sentences, it reads every sentence (model first,
        app.ai.model_tools); code still decides. Without it, or when it cannot be reached, the
        code rules read the sentences they know and Needle the rest."""
        resp = await self._handle(text, mail_ok, here, speaker)
        self._keep(resp, "web" if speaker is None else "telegram")
        return resp

    def every_sentence(self) -> bool:
        """The frontier model reads every sentence (Settings → Frontier model → sentences)."""
        return bool(self.frontier and self.frontier.commands_on)

    async def _handle(
        self, text: str, mail_ok: bool, here: tuple[float, float] | None, speaker: str | None
    ) -> CommandResponse:
        original = text
        asking = help_words.parse(original)
        if asking is not None:  # "hi Elsa", "expenses", "help with health": the guide
            decisions = [Decision("auto", "guide", {"topic": asking}, None, "help_words")]
            return self._respond(original, decisions, [{"topic": asking}], {}, 0, None, mail_ok)
        text = for_needle(original)  # "Ok add ... ?" -> "add ...?"; the log keeps the original
        if self.health is not None and health_words.setup(text) is not None:  # the web app
            say = ("The health setup is a short chat in Telegram: say “health setup” to Elsa's "
                   "bot there. Here, goals are on the Health page.")  # fmt: skip
            decisions = [Decision("refuse", None, {}, None, "health_failed", [say])]
            return self._respond(original, decisions, [{}], {}, 0, None, mail_ok)
        if not self.every_sentence():
            return await self._by_rules(original, text, mail_ok, here, speaker)
        try:
            return await self._by_model(original, text, mail_ok, here, speaker)
        except FrontierError as exc:
            if exc.kind != "offline":  # a key or provider problem is shown, not hidden
                decisions = [Decision("refuse", None, {}, None, "frontier_failed", [str(exc)])]
                return self._respond(original, decisions, [{}], {}, 0, None, mail_ok)
            # no internet: the code rules and Needle answer, and the answer says so
            note = f"{exc} Elsa's own rules answered instead."
            log.warning("Frontier model failed for a sentence (%s); code rules answer", exc.kind)
        try:
            resp = await self._by_rules(original, text, mail_ok, here, speaker, local=True)
        except NeedleUnavailable:
            decisions = [Decision("refuse", None, {}, None, "frontier_failed", [note])]
            return self._respond(original, decisions, [{}], {}, 0, None, mail_ok)
        resp.note = note
        return resp

    async def _by_rules(
        self,
        original: str,
        text: str,
        mail_ok: bool,
        here: tuple[float, float] | None,
        speaker: str | None,
        local: bool = False,
    ) -> CommandResponse:
        """The code rules first, then Needle (or the frontier model, unless `local`)."""
        mailing = mail_words.parse(text) if self.google is not None else None
        shopping = grocery_words.parse(text) if self.grocery and not mailing else None
        if mailing:  # "read the email from Lina", "draft an email to ...": Needle not asked
            response, latency_ms = {}, 0
            decisions = [await self._mail_decision(mailing, mail_ok)]
            proposed = [dict(decisions[0].args)]
            return self._respond(original, decisions, proposed, response, latency_ms, None,
                                 mail_ok)  # fmt: skip
        going = route_words.parse(text) if self.routes is not None and not shopping else None
        if going:  # "next bus to Odenplan": SL is asked, in code
            decisions = [await self._route_decision(going, here)]
            return self._respond(original, decisions, [dict(decisions[0].args)], {}, 0, None,
                                 mail_ok)  # fmt: skip
        planned = health_words.planned_meal(text) if self.health and not shopping else None
        said = None if planned or not self.health or shopping else health_words.meal_said(text)
        if planned or said:  # "calories for today's dinner", "dinner: soup and two breads"
            food, meal, day = (said.food, said.meal, None) if said else ("", *planned)
            decisions = [await self._meal_estimate(food, meal, day, speaker, "health_words")]
            return self._respond(original, decisions, [dict(decisions[0].args)], {}, 0, None,
                                 mail_ok)  # fmt: skip
        body = health_words.parse(text) if self.health is not None and not shopping else None
        if body:  # "my weight is 82 kg", "how many calories today?": read in code
            decisions = [self._health_decision(body, speaker)]
            return self._respond(original, decisions, [dict(decisions[0].args)], {}, 0, None,
                                 mail_ok)  # fmt: skip
        wish = None if shopping or not self.food else food_words.parse(text, self.clock())
        bare = (
            None
            if wish or shopping or not self.food
            else food_words.bare_change(text, self.clock())
        )
        intent = None if wish or shopping or bare else change_words.parse(text, self._today())
        asked = None
        if self.products and not (wish or intent or shopping or bare):
            asked = product_words.parse(text, self._today(), self.week_start)
        blocked = None if wish or intent or shopping or bare or asked else unsupported(text)
        if shopping:  # the shopping list: read in code, changes as a card
            response, latency_ms = {}, 0
            decisions = [self._grocery_decision(shopping)]
            proposed = [dict(decisions[0].args)]
        elif bare:  # "modify today dinner": no dish said, so ask for it (not a note, not a read)
            response, latency_ms = {}, 0
            day = "today" if bare.day == self._today() else f"{bare.day:%A %d %b}"
            meal = f"{day}'s {bare.meal}"
            ask = f"What should {meal} be? Say “change {meal} to fish and potato”."
            decisions = [Decision("refuse", None, {}, None, "meal_which", [ask])]
            proposed = [{}]
        elif intent:  # change or delete: matched to one item in code, Needle not asked
            response, latency_ms = {}, 0
            decisions = [self._change_decision(intent)]
            proposed = [dict(decisions[0].args)]
        elif wish:  # a food-plan sentence: a card, without asking Needle
            response, latency_ms = {}, 0
            args = {"date": wish.day.isoformat(), "meal": wish.meal, "food": wish.food or ""}
            decisions = [Decision("card", "plan_meal", args, None, "food_words")]
            proposed = [dict(args)]
        elif asked:  # "how many milk did we buy?": counted from products.md in code
            response, latency_ms = {}, 0
            args = self._product_args(asked)
            decisions = [Decision("auto", "product_stats", args, None, "product_words")]
            proposed = [dict(args)]
        elif blocked:  # a negation, or a change sentence in a shape not understood: refused
            response, latency_ms = {}, 0
            decisions = [Decision("refuse", None, {}, None, blocked)]
            proposed: list[dict] = [{}]
        elif quick := self._quick(text):
            # a plain question with one obvious meaning: read in code, Needle not asked
            response, latency_ms = {}, 0
            decisions, proposed = quick, [dict(d.args) for d in quick]
        else:
            categories = self.store.preferences()[0].expense_categories
            try:
                response, latency_ms = await self._propose(text, categories, local)
            except FrontierError as exc:
                response, latency_ms = {}, 0
                decisions = [Decision("refuse", None, {}, None, "frontier_failed", [str(exc)])]
                proposed = [{}]
            else:
                decisions, proposed = after_needle(text, response, self.policy, categories)
                decisions = await self._meals_not_events(text, decisions)
                decisions, proposed = await self._second_look(text, decisions, proposed)
        return self._respond(original, decisions, proposed, response, latency_ms, blocked,
                             mail_ok)  # fmt: skip

    def _respond(
        self,
        original: str,
        decisions: list[Decision],
        proposed: list[dict],
        response: dict,
        latency_ms: int,
        blocked: str | None,
        mail_ok: bool,
    ) -> CommandResponse:
        if not mail_ok:  # the unread list is Gmail too
            decisions = [
                Decision("refuse", None, {}, None, "mail_not_here") if d.tool == "check_mail"
                else d for d in decisions
            ]  # fmt: skip
        fixes = [
            TraceFix(tool=d.tool or "", arg=k, before=before.get(k), after=v)
            for d, before in zip(decisions, proposed, strict=True)
            for k, v in d.args.items()
            if before.get(k) != v
        ]
        validation = response.get("validation") or {}
        trace = Trace(
            guard=blocked,
            needle_calls=[
                TraceCall(name=str(c.get("name")), arguments=c.get("arguments") or {})
                for c in response.get("needle_calls") or response.get("function_calls") or []
            ],
            confidence=response.get("confidence"),
            reasoning=response.get("reasoning"),
            ungrounded=[str(u) for u in validation.get("ungrounded") or []],
            negation=bool(validation.get("negation")),
            policy={
                "refuse_below": self.policy.refuse_below,
                "read_auto_at": self.policy.read_auto_at,
                "note_auto_at": self.policy.note_auto_at,
            },
            decisions=[
                TraceDecision(
                    action=d.action,
                    tool=d.tool,
                    args=d.args,
                    reason=d.reason,
                    warnings=d.warnings,
                )  # fmt: skip
                for d in decisions
            ],
            fixes=fixes,
            source=str(response.get("source") or "code"),
        )
        command_id = "c-" + secrets.token_hex(4)
        items = [self._item(command_id, d) for d in decisions]
        self.log.append(
            {
                "id": command_id,
                "at": self.clock().isoformat(timespec="seconds"),
                "kind": "command",
                "text": original,
                "latency_ms": latency_ms,
                "trace": trace.model_dump(mode="json"),
                "items": [i.type for i in items],
            }
        )
        return CommandResponse(
            id=command_id,
            text=original,
            confidence=response.get("confidence"),
            latency_ms=latency_ms,
            items=items,
            trace=trace,
        )

    async def _meals_not_events(self, text: str, decisions: list[Decision]) -> list[Decision]:
        """A meal goes in Elsa's food plan, never in the calendar (and so not in Google): an
        add_event whose title is only a meal ("Dinner", with the dish as its place) becomes the
        food-plan card, or a question when no dish was said. "Christmas dinner" and "dinner
        with Sara" are occasions and stay events. Whichever model proposed it."""
        if self.food is None:
            return decisions
        out = []
        for d in decisions:
            meal = food_words.meal_title(str(d.args.get("title") or ""))
            if d.tool != "add_event" or d.action == "refuse" or meal is None:
                out.append(d)
                continue
            when = " ".join(str(d.args.get("when") or "").split())
            dish = " ".join(str(d.args.get("place") or "").split())
            if dish and food_words.ok_dish(dish):
                plan = {"meal": meal, "day": when, "food": dish}
                out.append(await self._from_model("plan_meal", plan, text, True, None, None))
                continue
            day = food_words.meal_day(when or None, meal, self.clock()) or self._today()
            name = "today" if day == self._today() else f"{day:%A %d %b}"
            out.append(Decision("refuse", None, {}, None, "meal_which", [
                f"Meals go in the food plan, not the calendar. What should {name}'s {meal} be? "
                f"Say “{meal} {name}: biryani”."]))  # fmt: skip
        return out

    async def _second_look(
        self, text: str, decisions: list[Decision], proposed: list[dict]
    ) -> tuple[list[Decision], list[dict]]:
        """A model's choice that contradicts the sentence is not shown as it is (app.ai.crosscheck).
        Code finds the doubt; then the frontier model judges it, if the person has switched it on
        for sentences (their sentence is not sent out otherwise). A choice that does not fit, or
        cannot be judged, becomes a question to the person instead of a wrong answer."""
        code = crosscheck.doubt(text, decisions)
        if code is None:
            return decisions, proposed
        ask = crosscheck.ASKS[code]
        if self.frontier and self.frontier.commands_on:
            chosen = next(d for d in decisions if d.action != "refuse" and d.tool)
            try:
                fits, question = await self.frontier.judge(
                    text, chosen.tool or "", chosen.args, crosscheck.CONCERNS[code]
                )
            except FrontierError:
                fits, question = False, ""  # no verdict: ask, do not guess
            if fits:
                return decisions, proposed
            ask = question or ask
        return [Decision("refuse", None, {}, None, "unsure", [ask])], [{}]

    # -- model first -------------------------------------------------------------------------

    async def _by_model(
        self,
        original: str,
        text: str,
        mail_ok: bool,
        here: tuple[float, float] | None,
        speaker: str | None,
    ) -> CommandResponse:
        """The frontier model reads the sentence and proposes calls from every tool; code turns
        each into a decision, as it does for a code rule's intent. FrontierError is the
        caller's: then the code rules answer."""
        categories = self.store.preferences()[0].expense_categories
        tools = build_all_tools(
            categories, mail=self.google is not None, routes=self.routes is not None,
            health=self.health is not None, meals=self.food_photos is not None,
            food=self.food is not None, grocery=self.grocery is not None,
            products=self.products is not None,
        )  # fmt: skip
        response, latency_ms = await self.frontier.route(text, tools)
        response["source"] = "frontier"
        calls = (response.get("function_calls") or [])[:MAX_CALLS]
        plain = [c for c in calls if c.get("name") not in STRUCTURED]
        decisions: list[Decision] = []
        proposed: list[dict] = []
        if plain or not calls:  # the classic tools (and "no call"): the same policy as Needle's
            part = response | {"function_calls": plain} if calls else response
            decisions, proposed = after_needle(text, part, self.policy, categories)
        for call in calls:
            if call.get("name") in STRUCTURED:
                args = call.get("arguments")
                args = args if isinstance(args, dict) else {}
                decisions.append(await self._from_model(call["name"], args, text, mail_ok, here,
                                                        speaker))  # fmt: skip
                proposed.append(dict(args))
        decisions = await self._meals_not_events(text, decisions)
        decisions, proposed = await self._second_look(text, decisions, proposed)
        return self._respond(original, decisions, proposed, response, latency_ms, None, mail_ok)

    async def _from_model(
        self,
        name: str,
        a: dict,
        text: str,
        mail_ok: bool,
        here: tuple[float, float] | None,
        speaker: str | None,
    ) -> Decision:
        """One of app.ai.model_tools' calls -> the decision its code rule would make. Every
        value is checked here: a model's argument is a proposal like any other."""

        def said(key: str, most: int = 200) -> str:
            value = a.get(key)
            return " ".join(value.split())[:most] if isinstance(value, str) else ""

        def ask(reason: str, say: str) -> Decision:
            return Decision("refuse", None, {}, None, reason, [say])

        def number(key: str) -> Decimal | None:
            value = a.get(key)
            if isinstance(value, bool) or not isinstance(value, int | float | str) or value == "":
                return None
            return Decimal(str(value))

        today = self._today()
        try:
            if name == "show_calendar":
                span = ranges.parse(said("period"), today, self.week_start) or ranges.parse(
                    text, today, self.week_start
                )
                if span is None:  # a period code cannot read: answered from the data
                    return Decision("auto", "ask_assistant", {"question": text}, None, "model")
                what = a.get("what") if a.get("what") in ("events", "reminders") else "both"
                args = {"start": span.start.isoformat(), "end": span.end.isoformat(),
                        "label": span.label, "what": what}  # fmt: skip
                return Decision("auto", "list_events", args, None, "model")
            if name == "change_item":
                op = "delete" if a.get("action") == "delete" else "edit"
                new = said("new")
                if op == "edit" and not new:
                    return ask(
                        "change_failed",
                        "What should it become? Say, for example, “move "
                        "the dentist to 10:30” or “change the last expense to 300”.",
                    )
                intent = change_words.intent_of(
                    op, said("item", 100), said("day"), a.get("kind"), a.get("latest") is True,
                    new, a.get("receipt") is True, today,
                )  # fmt: skip
                if not (intent.words or intent.last or intent.day or intent.kind):
                    return Decision("refuse", None, {}, None, "edit_or_delete")
                return self._change_decision(intent)
            if name == "plan_meal" and self.food is not None:
                meal = a.get("meal")
                if meal not in ("breakfast", "lunch", "dinner"):
                    return ask("meal_which", "Which meal: breakfast, lunch or dinner?")
                day = food_words.meal_day(said("day") or None, meal, self.clock())
                if day is None:
                    return ask("meal_which", f"I couldn't read the day “{said('day')}”.")
                food = said("food", 60)
                if not food:
                    when = "today" if day == today else f"{day:%A %d %b}"
                    return ask("meal_which", f"What should {when}'s {meal} be? Say “change "
                               f"{when}'s {meal} to fish and potato”.")  # fmt: skip
                args = {"date": day.isoformat(), "meal": meal, "food": food_words.food_name(food)}
                return Decision("card", "plan_meal", args, None, "model")
            if name == "meal_calories":
                meal = a.get("meal") if a.get("meal") in ("breakfast", "lunch", "dinner",
                                                          "snack") else ""  # fmt: skip
                return await self._meal_estimate(said("food"), meal, said("day") or None,
                                                 speaker, "model")  # fmt: skip
            if name == "shopping_list" and self.grocery is not None:
                op = a.get("action")
                if op not in ("show", "add", "remove", "never", "skip", "always"):
                    return ask(
                        "unsure",
                        "Do you want to see the shopping list, or add or remove " "something?",
                    )
                raw = a.get("items") if isinstance(a.get("items"), list) else []
                names = [" ".join(str(n).split())[:40] for n in raw if str(n).strip()][:10]
                if op != "show" and not names:
                    return ask(
                        "unsure", "Which items? Say “add milk and eggs to the shopping " "list”."
                    )
                cadence = {"two weeks": "biweekly", "month": "monthly"}.get(
                    a.get("every"), "weekly"
                )
                days = a.get("days") if isinstance(a.get("days"), int) else 14
                intent = grocery_words.GroceryIntent(op, names, cadence, min(max(days, 1), 90))
                return self._grocery_decision(intent)
            if name == "purchases" and self.products is not None:
                kind = a.get("question")
                asked = None
                if kind in ("count", "spend", "last", "overview"):
                    asked = product_words.question_of(
                        kind,
                        said("item", 40),
                        said("shop", 30),
                        said("period"),
                        today,
                        self.week_start,
                    )
                if asked is None:  # not something on a receipt: answered from the data
                    return Decision("auto", "ask_assistant", {"question": text}, None, "model")
                return Decision("auto", "product_stats", self._product_args(asked), None,
                                "model")  # fmt: skip
            if name == "health" and self.health is not None:
                op = a.get("action")
                if op not in ("log", "goal", "ask"):
                    return ask(
                        "health_failed",
                        "Do you want to log a number, set a goal, or " "see how you are doing?",
                    )
                kind = a.get("kind")
                kind = kind if kind in ("weight", "sugar", "calories", "steps", "activity",
                                        "water") else None  # fmt: skip
                if op != "ask" and kind is None:
                    return ask(
                        "health_failed",
                        "Which one: weight, blood sugar, calories, " "steps, activity or water?",
                    )
                period = a.get("period")
                period = period if period in ("yesterday", "this week", "last week",
                                              "this month") else "today"  # fmt: skip
                intent = health_words.HealthIntent(
                    op, kind, number("value"), number("high"), said("by", 40), said("note", 60),
                    said("person", 40), period,
                )  # fmt: skip
                return self._health_decision(intent, speaker)
            if name == "check_mail" and self.google is not None:
                return Decision("auto", "check_mail", {}, None, "model")
            if name in ("read_mail", "draft_mail") and self.google is not None:
                if name == "read_mail":
                    mail = mail_words.MailIntent("read", said("sender", 60), said("about", 100))
                else:
                    mail = mail_words.MailIntent(
                        "draft",
                        said("to", 60),
                        said("about", 100),
                        said("message", 500),
                        a.get("reply") is True,
                    )
                return await self._mail_decision(mail, mail_ok)
            if name == "find_route" and self.routes is not None:
                if not (to := said("to", 80)):
                    return ask("route_failed", "Where do you want to go?")
                mode = a.get("mode") if a.get("mode") in ("bus", "metro", "train", "tram",
                                                          "boat") else ""  # fmt: skip
                going = route_words.RouteIntent(to, said("from", 80), said("when"),
                                                a.get("arrive") is True, mode)  # fmt: skip
                return await self._route_decision(going, here)
        except (TypeError, ValueError, InvalidOperation):
            return ask("unsure", "I am not sure I understood that. Can you say it another way?")
        return Decision("refuse", None, {}, None, "unknown_tool")

    def _product_args(self, asked: product_words.ProductQuestion) -> dict:
        return {
            "kind": asked.kind, "term": asked.term, "shop": asked.shop,
            "start": asked.start.isoformat() if asked.start else "",
            "end": asked.end.isoformat() if asked.end else "", "label": asked.label,
        }  # fmt: skip

    async def _meal_estimate(
        self, food: str, meal: str, day: str | None, speaker: str | None, reason: str
    ) -> Decision:
        """A meal's calories, estimated by the frontier model from its words (under the Food
        photos switch): what was eaten, or the dish planned for that meal. Nothing is logged
        until the person checks the estimate and saves it."""
        fail = lambda say: Decision("refuse", None, {}, None, "health_failed", [say])  # noqa: E731
        if self.food_photos is None or self.health is None:
            return fail("Calorie estimates are not set up here.")
        if speaker == "":
            return fail("Who is this chat for? Choose the person in Elsa → Settings → "
                        "Telegram; then say it again.")  # fmt: skip
        try:
            person = self.health.person(speaker)
        except HealthProblem as exc:
            return fail(str(exc))
        if not food:
            if meal not in ("breakfast", "lunch", "dinner"):
                return fail("Which meal? Say “calories for today's dinner”, or what you ate, "
                            "like “dinner: chicken soup and two breads”.")  # fmt: skip
            today = self._today()
            on = resolve(day, today).date if day else today
            if on is None:
                return fail(f"I couldn't read the day “{day}”.")
            planned = self.food.planned(on, meal) if self.food else None
            when = "today" if on == today else f"{on:%A %d %b}"
            if not planned:
                return fail(f"Nothing is planned for {when}'s {meal}. Say what you ate, like "
                            f"“{meal}: chicken soup and two breads”.")  # fmt: skip
            food = planned
        try:
            draft = await self.food_photos.estimate_words(food, person, meal)
        except PhotoProblem as exc:
            return fail(str(exc))
        args = {"draft": draft.id, "food": food, "meal": draft.meal, "person": person}
        return Decision("auto", "estimate_meal", args, None, reason)

    def _keep(self, resp: CommandResponse, channel: str) -> None:
        """The example for training later (app.services.training), and whether to ask for a
        rating. Never in the way of the answer."""
        if self.training is None:
            return
        try:
            trace = resp.trace
            model = ""
            if trace.source == "frontier" and self.frontier:
                model = self.frontier.config().get("model", "")
            elif trace.source == "needle":
                model = "needle"
            self.training.example(
                resp.id, resp.text, channel, trace.source, model,
                [c.model_dump() for c in trace.needle_calls],
                [d.model_dump() for d in trace.decisions], [i.type for i in resp.items],
            )  # fmt: skip
            tools = [getattr(i, "tool", "") for i in resp.items]
            asked = trace.source != "code" and all(i.type == "result" for i in resp.items)
            resp.rate = asked and self.training.wants_rating(resp.text, tools)
        except Exception:
            log.exception("Could not keep the training example")

    def rate(self, command_id: str, good: bool, channel: str) -> bool:
        return bool(self.training) and self.training.rate(command_id, good, channel)

    # -- routes ----------------------------------------------------------------------------

    async def _route_decision(
        self, intent: route_words.RouteIntent, here: tuple[float, float] | None
    ) -> Decision:
        try:
            found = await self.routes.plan(intent, here)
        except RouteError as exc:
            return Decision("refuse", None, {}, None, "route_failed", [str(exc)])
        self._planned[found.id] = found
        while len(self._planned) > 20:
            self._planned.pop(next(iter(self._planned)))
        args = {"id": found.id, "to": intent.to, "from": intent.origin, "when": intent.when}
        return Decision("auto", "find_route", args, None, "route_words")

    # -- mail --------------------------------------------------------------------------------

    def _keep_opened(self, msg: MailMessage) -> None:
        self._opened[msg.id] = msg
        while len(self._opened) > 20:
            self._opened.pop(next(iter(self._opened)))

    async def _mail_decision(self, intent: mail_words.MailIntent, mail_ok: bool) -> Decision:
        """One email opened, or a draft written for a card. Gmail is asked here, in code."""
        if not mail_ok:
            return Decision("refuse", None, {}, None, "mail_not_here")
        google = self.google
        fail = lambda say: Decision("refuse", None, {}, None, "mail_failed", [say])  # noqa: E731
        if not google.can_read() and not (intent.op == "draft" and google.can_draft()):
            return fail("Gmail is not connected. Connect it in Settings → Google.")
        if intent.op == "draft" and not google.can_draft():
            return fail("To draft emails, press “Allow Gmail drafts” in Elsa → Settings → "
                        "Google (Google asks once more).")  # fmt: skip
        try:
            if intent.op == "read" or intent.reply:
                msg = await google.find_message(intent.who, "" if intent.reply else intent.about)
                if msg is None:
                    who = f" from {intent.who}" if intent.who else ""
                    about = f" about {intent.about}" if intent.about and not intent.reply else ""
                    return fail(f"I found no email{who}{about}.")
                self._keep_opened(msg)
                if intent.op == "read":
                    args = {"id": msg.id, "who": intent.who, "about": intent.about}
                    return Decision("auto", "read_mail", args, None, "mail_words")
                return await self._draft_decision(intent, msg)
            return await self._draft_decision(intent, None)
        except GoogleError as exc:
            return fail(str(exc))

    async def _draft_decision(
        self, intent: mail_words.MailIntent, original: MailMessage | None
    ) -> Decision:
        warnings: list[str] = []
        if original:  # a reply goes to whoever wrote, in the same conversation
            name, to = original.sender, original.address
            subject = original.subject
            if not re.match(r"(?i)re:", subject):
                subject = f"Re: {subject}"
        else:
            found = await self.google.address_of(intent.who) if intent.who else None
            name, to = (found[0] or intent.who, found[1]) if found else (intent.who, "")
            if not to:
                who = intent.who or "who it is for"
                warnings.append(f"I don't know the email address of {who}; type it in.")
            what = intent.about or intent.message
            subject = " ".join(what.split()[:8]).rstrip(",.;:") if what else ""
            subject = subject[:1].upper() + subject[1:]
        body, by = await self._write_mail(name, intent.message or intent.about, original)
        if not (intent.message or intent.about):
            warnings.append("Write what the email should say.")
        elif by == "qwen":
            warnings.append("Written by Qwen on the Pi: read it through before saving.")
        args = {"to": to, "name": name, "subject": subject, "body": body,
                "reply_id": original.id if original else "",
                "reply_to": original.subject if original else "", "by": by}  # fmt: skip
        return Decision("card", "draft_mail", args, None, "mail_words", warnings)

    def _me(self) -> str:
        family = self.store.profile()[0].family
        me = next((m.name for m in family if m.relation.casefold() in ("me", "myself", "self")),
                  "")  # fmt: skip
        return me[:1].upper() + me[1:]

    async def _write_mail(
        self, name: str, message: str, original: MailMessage | None
    ) -> tuple[str, str]:
        """The email's words: (body, who wrote them). The frontier model writes them if it is
        switched on for answers, else Qwen; a reply that is empty, too long or has blanks to fill
        in is not used, and code writes a plain one instead."""
        first = (name.split() or [""])[0].strip("\"'")
        hello = f"Hi {first}," if first and "@" not in first else "Hi,"
        me = self._me()
        sign = f"Best regards,\n{me}" if me else "Best regards,"
        said = message.strip()
        if said and said[-1] not in ".!?":
            said += "."
        plain = (
            f"{hello}\n\n{said[:1].upper() + said[1:]}\n\n{sign}"
            if said
            else f"{hello}\n\n\n\n{sign}"
        )
        if not said:
            return plain, "code"
        ask = (
            f"Write a short, friendly email to {first or 'them'}"
            + (f" from {me}" if me else "")
            + f". What it must say: {said}\n"
            + (f"It answers this email from them:\n{original.text[:800]}\n" if original else "")
            + "Use only what it must say; do not add facts, dates, promises or names. No subject "
            "line. Start with a greeting and end with "
            + (f"“Best regards, {me}”." if me else "“Best regards”.")
        )
        messages = [{"role": "system", "content": "You write short emails. Plain text only."},
                    {"role": "user", "content": ask}]  # fmt: skip
        by = "frontier" if self.frontier and self.frontier.answers_on else "qwen"
        try:
            if by == "frontier":
                text = "".join([p async for p in self.frontier.stream(messages, max_tokens=500)])
            elif self.llm is not None:
                text = await self.llm.complete(messages, max_tokens=300)
            else:
                return plain, "code"
        except Exception as exc:  # the model is down or refused: the plain one is still right
            log.info("Draft email written by code: %s", exc)
            return plain, "code"
        text = re.sub(r"(?im)^subject:.*\n+", "", text.strip()).strip()
        if not text or len(text) > 1500 or re.search(r"\[[^\]]*\]|<[^>]*>|\{[^}]*\}", text):
            return plain, "code"
        return text, by

    async def _save_draft(self, body: ConfirmIn) -> Saved:
        target = self._targets.get((body.command_id, body.tool))
        if target is None or body.mail_draft is None or self.google is None:
            raise Invalid("this card is no longer valid; send the command again")
        draft = body.mail_draft
        name, address = parseaddr(draft.to.strip())
        if "@" not in address or not re.fullmatch(r"[^@\s]+@[^@\s]+\.\w+", address):
            raise Invalid("type the email address it should go to")
        reply = self._opened.get(target[1]) if target[1] else None
        to = formataddr((name, address)) if name else address
        try:
            draft_id = await self.google.save_draft(to, draft.subject.strip(), draft.body, reply)
        except GoogleError as exc:
            raise Invalid(str(exc)) from exc
        subject = f"“{draft.subject.strip()}” " if draft.subject.strip() else ""
        return Saved(tool="draft_mail", entry_id=draft_id,
                     message=f"Saved to your Gmail drafts: {subject}to {address}. It is not "
                     "sent: open Gmail to check it and press Send.")  # fmt: skip

    def _product_stats(self, args: dict) -> Result:
        if self.products is None:
            return Result(tool="product_stats", title="Shopping", message="Not set up.")
        start = date.fromisoformat(args["start"]) if args.get("start") else None
        end = date.fromisoformat(args["end"]) if args.get("end") else None
        label = _when_words(str(args.get("label") or "so far"))
        if args.get("kind") == "overview":
            answer = self.products.overview(
                start or date(2000, 1, 1), end or self._today(), label, args.get("shop") or None
            )
        else:
            answer = self.products.ask(str(args.get("term", "")), start, end, label)
        return Result(tool="product_stats", title="What you bought", message=answer.text)

    def _quick(self, text: str) -> list[Decision] | None:
        """A question with one obvious meaning, read in code (Needle and the frontier model are
        not asked): any day, week or month of the calendar and reminders first, then the
        plain today-questions."""
        if found := agenda_words.parse(text, self._today(), self.week_start):
            return [found]
        return read_decisions(text, self.store.preferences()[0].expense_categories)

    def _item(self, command_id: str, d: Decision) -> Refusal | Card | Result | Saved:
        if d.action == "refuse":
            message = d.warnings[0] if d.reason in FAILURES else REFUSALS[d.reason]
            return Refusal(reason=d.reason, message=message)
        try:
            if d.action == "auto":
                if d.tool in ANY_READ:
                    return self._read(d.tool, d.args)
                if d.tool == "add_note":
                    return self._save_note(NoteIn(text=str(d.args.get("text", ""))))
            card = self._card(d)
        except (ValueError, Invalid):
            card = self._card(d)
        self._pending.setdefault(command_id, set()).add(card.tool)
        if d.tool in CHANGE_TOOLS:
            self._targets[(command_id, d.tool)] = (d.args["kind"], d.args["id"], d.args["label"])
        if d.tool == "grocery_edit":  # what Yes does is held here, not taken from the browser
            self._targets[(command_id, d.tool)] = ("grocery", json.dumps(d.args), d.args["label"])
        if d.tool in ("log_health", "health_goal"):  # what Yes saves is held here
            self._targets[(command_id, d.tool)] = ("health", json.dumps(d.args), d.args["label"])
        if d.tool == "draft_mail":  # which email a reply answers is held here too
            self._targets[(command_id, d.tool)] = ("mail", d.args["reply_id"], d.args["name"])
        return card

    # -- cards -----------------------------------------------------------------------------

    def _today(self) -> date:
        return self.clock().date()

    def _card(self, d: Decision) -> Card:
        args, warnings = d.args, list(d.warnings)
        card = Card(tool=d.tool, question="", confidence=d.confidence)
        if d.tool == "add_event":
            card.event, card.question = self._event_draft(args, warnings)
        elif d.tool == "add_reminder":
            card.reminder, card.question = self._reminder_draft(args, warnings)
        elif d.tool == "log_expense":
            card.expense, card.question = self._expense_draft(args, warnings)
        elif d.tool == "add_note":
            card.note = NoteDraft(text=str(args.get("text", "")).strip())
            card.question = "Save this note?"
        elif d.tool == "plan_meal":
            card.meal, card.question = self._meal_draft(args, warnings)
        elif d.tool in CHANGE_TOOLS:
            self._change_card(card, args)
        elif d.tool in ("grocery_edit", "log_health", "health_goal"):
            card.read_args = {"edit": str(args["label"])}
            card.question = str(args["label"])
        elif d.tool == "draft_mail":
            card.mail_draft = MailDraft(to=args["to"], name=args["name"], subject=args["subject"],
                                        body=args["body"], reply_to=args["reply_to"],
                                        written_by=args["by"])  # fmt: skip
            who = args["name"] or args["to"] or "someone"
            what = "this reply" if args["reply_id"] else "this email"
            card.question = f"Save {what} to {who} in your Gmail drafts? It is not sent."
        else:
            card.read_args = {k: str(v) for k, v in args.items() if v is not None}
            card.question = self._read_question(d.tool, card.read_args)
        card.warnings = warnings  # set last: the draft builders append to this list
        return card

    async def _propose(
        self, text: str, categories: list[str], local: bool = False
    ) -> tuple[dict, int]:
        """Needle reads the sentence, unless the frontier model is switched on in Settings:
        then it does, and Needle is not asked (a failure is shown, not hidden). `local`: the
        frontier model could not be reached, so Needle reads it."""
        if self.every_sentence() and not local:
            response, ms = await self.frontier.propose(text, categories)
            return response | {"source": "frontier"}, ms
        response, ms = await self.needle.propose(text)
        return response | {"source": "needle"}, ms

    def _change_decision(self, intent: change_words.ChangeIntent) -> Decision:
        today = self._today()
        try:
            hit = changes.find(self.store, intent, today, self.google)
            if intent.receipt:  # "the receipt of my last expense": the receipt, not the expense
                return self._receipt_decision(hit)
            args = {"kind": hit.kind, "id": hit.item.id, "label": changes.label(hit)}
            if intent.op == "delete":
                return Decision("card", "delete_item", args, None, "change_words")
            categories = self.store.preferences()[0].expense_categories
            args["values"] = changes.new_values(hit, intent, categories, today)
            return Decision("card", "edit_item", args, None, "change_words")
        except Misunderstood as exc:
            return Decision("refuse", None, {}, None, "change_failed", [str(exc)])

    def _grocery_decision(self, intent: grocery_words.GroceryIntent) -> Decision:
        if intent.op == "show":
            return Decision("auto", "list_grocery", {}, None, "grocery_words")
        assert self.grocery is not None
        names = intent.names
        if intent.op == "remove":
            names = [n for n in names if self.grocery.find_open(n)]
            if not names:
                said = " and ".join(intent.names)
                return Decision("refuse", None, {}, None, "change_failed",
                                [f"“{said}” is not on your shopping list."])  # fmt: skip
        what = " and ".join(f"“{n}”" for n in names)
        cadence = {"weekly": "every week", "biweekly": "every two weeks", "monthly": "every month"}
        label, done = {
            "add": (f"Add {what} to your shopping list?", f"Added {what} to your shopping list."),
            "remove": (f"Take {what} off your shopping list?", f"Took {what} off your list."),
            "never": (f"Never suggest {what} again?", f"I won't suggest {what} again."),
            "skip": (f"Leave {what} out of the suggestions for {intent.days} days?",
                     f"I'll leave {what} out for {intent.days} days."),
            "always": (f"Always put {what} on the list, {cadence[intent.cadence]}?",
                       f"{what} will be on the list {cadence[intent.cadence]}."),
        }[intent.op]  # fmt: skip
        args = {"op": intent.op, "names": names, "cadence": intent.cadence, "days": intent.days,
                "label": label, "done": done}  # fmt: skip
        return Decision("card", "grocery_edit", args, None, "grocery_words")

    # -- health ------------------------------------------------------------------------------

    def _health_decision(self, intent: health_words.HealthIntent, speaker: str | None) -> Decision:
        fail = lambda say: Decision("refuse", None, {}, None, "health_failed", [say])  # noqa: E731
        try:
            if speaker == "":
                return fail("Who is this chat for? Choose the person in Elsa → Settings → "
                            "Telegram; then health is theirs here.")  # fmt: skip
            person = self.health.person(intent.who or speaker)
            if speaker is not None and person.casefold() != self.health.person(speaker).casefold():
                return fail(f"In this chat I only show and log {speaker}'s health.")
        except HealthProblem as exc:
            return fail(str(exc))
        today = self._today()
        if intent.op == "ask":
            start, end, label = self._health_period(intent.period, today)
            args = {"person": person, "kind": intent.kind or "", "start": start.isoformat(),
                    "end": end.isoformat(), "label": label}  # fmt: skip
            return Decision("auto", "health_stats", args, None, "health_words")
        kind = intent.kind or ""
        if intent.value is None:
            return fail("I couldn't read the number.")
        if intent.op == "goal":
            by = by_date(intent.by, today) if intent.by else None
            if intent.by and by is None:
                return fail(f"I couldn't read “by {intent.by}”. Try “by March” or “by 2027-03-31”.")
            from app.storage.health import Goal

            text = goal_text(Goal(person=person, kind=kind, value=intent.value, high=intent.high,
                                  by=by))  # fmt: skip
            name = {"calories": "calorie", "steps": "step"}.get(kind, kind)
            label = f"Set {person}'s {name} goal: {text}?"
            args = {"op": "goal", "person": person, "kind": kind, "value": str(intent.value),
                    "high": str(intent.high) if intent.high is not None else "",
                    "by": by.isoformat() if by else "", "label": label,
                    "done": f"{person}'s {name} goal: {text}."}  # fmt: skip
            return Decision("card", "health_goal", args, None, "health_words")
        unit = {"weight": "kg", "sugar": "mmol/L", "calories": "kcal", "steps": "steps",
                "activity": "min", "water": "glasses"}[kind]  # fmt: skip
        note = f" ({intent.note})" if intent.note else ""
        what = f"{show(intent.value, kind)} {unit}{note}"
        now = self.clock()
        label = f"Log {kind} {what} for {person}, today {now:%H:%M}?"
        args = {"op": "log", "person": person, "kind": kind, "value": str(intent.value),
                "note": intent.note, "label": label,
                "done": f"Logged {kind} {what} for {person}."}  # fmt: skip
        return Decision("card", "log_health", args, None, "health_words")

    def _health_period(self, period: str, today: date) -> tuple[date, date, str]:
        if period == "yesterday":
            day = today - timedelta(days=1)
            return day, day, "yesterday"
        if period == "this week":
            start, _ = week_bounds(today, self.week_start)
            return start, today, "this week"
        if period == "last week":
            start, end = week_bounds(today - timedelta(days=7), self.week_start)
            return start, end, "last week"
        if period == "this month":
            return today.replace(day=1), today, "this month"
        return today, today, "today"

    def _health_write(self, body: ConfirmIn) -> Saved:
        target = self._targets.get((body.command_id, body.tool))
        if target is None or self.health is None:
            raise Invalid("this card is no longer valid; send the command again")
        what = json.loads(target[1])
        try:
            if what["op"] == "goal":
                self.health.set_goal(
                    what["person"], what["kind"], Decimal(what["value"]),
                    Decimal(what["high"]) if what["high"] else None,
                    Date.fromisoformat(what["by"]) if what["by"] else None,
                )  # fmt: skip
                return Saved(tool=body.tool, entry_id="", message=what["done"])
            r = self.health.add(what["person"], what["kind"], Decimal(what["value"]), what["note"])
        except HealthProblem as exc:
            raise Invalid(str(exc)) from exc
        return Saved(tool=body.tool, entry_id=r.id, message=what["done"])

    def _grocery(self, body: ConfirmIn) -> Saved:
        """Exactly what the card said, from the copy kept here, never from the browser."""
        target = self._targets.get((body.command_id, body.tool))
        if target is None or self.grocery is None:
            raise Invalid("this card is no longer valid; send the command again")
        what = json.loads(target[1])
        for name in what["names"]:
            if what["op"] == "add":
                self.grocery.add(name)
            elif what["op"] == "remove":
                if entry := self.grocery.find_open(name):
                    self.grocery.remove(entry.id)
            else:
                self.grocery.rule(what["op"], name, what["cadence"], what["days"])
        return Saved(tool=body.tool, entry_id="", message=what["done"])

    def _receipt_decision(self, hit: Hit) -> Decision:
        receipt = self.receipts.receipt_of(hit.item.id) if self.receipts else None
        if receipt is None:
            say = f"{changes.label(hit)} has no receipt."
            return Decision("refuse", None, {}, None, "change_failed", [say[:1].upper() + say[1:]])
        label = f"the receipt ({len(receipt.items)} items) of {changes.label(hit)}"
        args = {"kind": "receipt", "id": receipt.id, "label": label}
        return Decision("card", "delete_item", args, None, "change_words")

    def _change_card(self, card: Card, args: dict) -> None:
        kind, name = args["kind"], args["label"]
        card.change = ChangeDraft(op="delete" if card.tool == "delete_item" else "edit",
                                  kind=kind, item=name)  # fmt: skip
        if card.tool == "delete_item":
            card.question = (
                f"Remove {name}? The expense stays." if kind == "receipt" else f"Delete {name}?"
            )
            card.read_args = {"delete": name}
            return
        values, entry_id = args["values"], args["id"]
        if kind == "event":
            card.event = EventDraft(**values)
            after = Hit(kind, Event(id=entry_id, **values))
        elif kind == "reminder":
            card.reminder = ReminderDraft(**values)
            after = Hit(kind, Reminder(id=entry_id, **values))
        else:
            card.expense = ExpenseDraft(**values)
            after = Hit(kind, Expense(id=entry_id, currency=self.currency, **values))
        card.question = f"Change {name} → {changes.label(after)}?"

    def _event_draft(self, args: dict, warnings: list[str]) -> tuple[EventDraft, str]:
        phrase = str(args.get("when", ""))
        w = resolve(phrase, self._today())
        warnings += w.notes
        if w.repeat:
            warnings.append("Repeating events are not supported; this saves one event.")
        if w.date is None:
            warnings.append(f"Pick a date: I could not read a date in '{phrase}'.")
        draft = EventDraft(
            date=w.date,
            all_day=w.time is None,
            start=w.time,
            end=w.end,
            title=str(args.get("title", "")).strip(),
            place=str(args.get("place") or "").strip(),
        )
        when = describe_when(draft.date, draft.start, draft.end)
        return draft, f"Add “{draft.title}”{when}?"

    def _reminder_draft(self, args: dict, warnings: list[str]) -> tuple[ReminderDraft, str]:
        phrase = str(args.get("when", ""))
        text = str(args.get("text", "")).strip()
        w = resolve(phrase, self._today())
        warnings += w.notes
        if w.repeat == "daily":
            draft = ReminderDraft(kind="daily", time=w.time, text=text)
            when = f" every day{at_time(w.time)}"
        elif w.repeat == "weekly":
            draft = ReminderDraft(kind="weekly", weekday=w.weekday, time=w.time, text=text)
            when = f" every {DAY_NAMES[w.weekday]}{at_time(w.time)}"
        else:
            day = w.date
            if day is None and w.time is not None:
                now = self.clock()
                day = now.date() if w.time > now.time() else now.date() + timedelta(days=1)
            draft = ReminderDraft(kind="once", date=day, time=w.time, text=text)
            when = describe_when(day, w.time, None)
        if draft.kind != "once" and draft.time is None:
            warnings.append("Pick a time for this repeating reminder.")
        if draft.kind == "once" and draft.date is None:
            warnings.append(f"Pick a date: I could not read a date in '{phrase}'.")
        return draft, f"Remind you to “{text}”{when}?"

    def _expense_draft(self, args: dict, warnings: list[str]) -> tuple[ExpenseDraft, str]:
        try:
            amount = Decimal(str(args.get("amount"))).quantize(Decimal("0.01"))
            if amount <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            amount = None
            warnings.append("Enter the amount: I could not read it.")
        category = str(args.get("category") or "").strip().lower()
        allowed = self.store.preferences()[0].expense_categories
        if allowed and category not in allowed:
            if category:
                warnings.append(f"'{category}' is not one of your categories; pick one.")
            category = ""
        draft = ExpenseDraft(
            date=self._today(),
            amount=amount,
            category=category,
            note=str(args.get("note") or "").strip(),
        )
        if amount is None:
            shown = "an amount"
        else:
            number = amount if amount != amount.to_integral() else amount.to_integral()
            shown = f"{number} {self.currency}"
        return draft, f"Log {shown}, {category or 'no category'}, today?"

    def _meal_draft(self, args: dict, warnings: list[str]) -> tuple[MealDraft, str]:
        day, meal = Date.fromisoformat(args["date"]), args["meal"]
        food = str(args.get("food") or "")
        if not food:  # "something else"
            other = self.food.suggestion(day, meal)
            food = other.name if other else ""
            if other is None:
                warnings.append(f"There is no other {meal} in your foods yet; type one.")
        if food and not any(f.name.casefold() == food.casefold() for f in self.food.data().foods):
            warnings.append(f"“{food}” is not in your foods yet; it will be added for {meal}.")
        draft = MealDraft(date=day, meal=meal, food=food)
        label = f"{DAY_NAMES[day.weekday()]} {day.day} {day:%b}"
        return draft, f"{label}, {meal}: {food or 'something else'}?"

    def _read_question(self, tool: str, args: dict[str, str]) -> str:
        if tool == "list_events":
            return f"Show events for {args.get('label') or args.get('range', 'this week')}?"
        if tool == "expense_summary":
            what = f" on {args['category']}" if args.get("category") else ""
            period = args.get("period", "month")
            return f"Show spending{what} {'today' if period == 'today' else f'this {period}'}?"
        if tool == "get_briefing":
            return f"Show the {args.get('part', 'all')} briefing?"
        if tool == "check_mail":
            return "Check your unread mail?"
        if tool == "web_search":
            return f"Search the web for “{args.get('query', '')}”? (This is sent to Perplexity.)"
        return f"Ask: “{args.get('question', '')}”?"

    # -- confirming a card -----------------------------------------------------------------

    async def confirm(self, body: ConfirmIn) -> Saved | Result:
        tools = self._pending.get(body.command_id, set())
        if body.tool not in tools:
            raise Invalid("this card is no longer valid; send the command again")
        if body.tool == "draft_mail":
            item: Saved | Result = await self._save_draft(body)
        elif body.tool in CHANGE_TOOLS:
            item = self._change(body)
        elif body.tool == "grocery_edit":
            item = self._grocery(body)
        elif body.tool in ("log_health", "health_goal"):
            item = self._health_write(body)
        elif body.tool in ANY_READ:
            item = self._read(body.tool, body.read_args or {})
        elif body.tool == "plan_meal":
            item = self._plan_meal(body.meal)
        else:
            item = self._write(body)
        tools.discard(body.tool)
        self._targets.pop((body.command_id, body.tool), None)
        if not tools:
            self._pending.pop(body.command_id, None)
        self.log.append(
            {
                "id": body.command_id,
                "at": self.clock().isoformat(timespec="seconds"),
                "kind": "confirm",
                "tool": body.tool,
                "entry_id": getattr(item, "entry_id", None),
                "fields": body.model_dump(
                    exclude={"command_id", "tool"}, exclude_none=True, mode="json"
                ),
            }
        )
        if self.training is not None:
            fields = body.model_dump(exclude={"command_id", "tool"}, exclude_none=True,
                                     mode="json")  # fmt: skip
            self.training.outcome(body.command_id, body.tool, "confirmed", fields)
        return item

    def cancel(self, body: CancelIn) -> None:
        tools = self._pending.get(body.command_id, set())
        tools.discard(body.tool)
        self._targets.pop((body.command_id, body.tool), None)
        if not tools:
            self._pending.pop(body.command_id, None)
        self.log.append(
            {
                "id": body.command_id,
                "at": self.clock().isoformat(timespec="seconds"),
                "kind": "cancel",
                "tool": body.tool,
            }
        )
        if self.training is not None:
            self.training.outcome(body.command_id, body.tool, "cancelled")

    def _write(self, body: ConfirmIn) -> Saved:
        if body.tool not in WRITE_TOOLS:
            raise Invalid(f"'{body.tool}' cannot be saved")
        payload = {
            "add_event": body.event,
            "add_reminder": body.reminder,
            "log_expense": body.expense,
            "add_note": body.note,
        }[body.tool]
        if payload is None:
            raise Invalid(f"missing the fields for {body.tool}")
        if body.tool == "add_event":
            e = self.actions.add_event(payload)
            return Saved(tool=body.tool, entry_id=e.id, message=f"Added “{e.title}”.")
        if body.tool == "add_reminder":
            r = self.actions.add_reminder(payload)
            return Saved(tool=body.tool, entry_id=r.id, message=f"Reminder set: “{r.text}”.")
        if body.tool == "log_expense":
            x = self.actions.log_expense(payload)
            return Saved(
                tool=body.tool,
                entry_id=x.id,
                message=f"Logged {x.amount} {x.currency} on {x.category}.",
            )
        return self._save_note(payload)

    def _change(self, body: ConfirmIn) -> Saved:
        """Changes or deletes the item the card named, never one the browser picks."""
        target = self._targets.get((body.command_id, body.tool))
        if target is None:
            raise Invalid("this card is no longer valid; send the command again")
        kind, entry_id, name = target
        a = self.actions
        remote = kind == "event" and entry_id.startswith("g-") and self.google is not None
        if body.tool == "delete_item" and kind == "receipt" and self.receipts is not None:
            self.receipts.delete(entry_id)  # the photo and its items; its expenses stay
            return Saved(tool=body.tool, entry_id=entry_id, message=f"Removed {name}.")
        if body.tool == "delete_item" and remote:
            self.google.change_remote(entry_id, "delete")
            return Saved(tool=body.tool, entry_id=entry_id, message=f"Deleted {name}.")
        if body.tool == "delete_item":
            {"event": a.delete_event, "reminder": a.delete_reminder,
             "expense": a.delete_expense, "note": a.delete_note}[kind](entry_id)  # fmt: skip
            return Saved(tool=body.tool, entry_id=entry_id, message=f"Deleted {name}.")
        payload = {"event": body.event, "reminder": body.reminder, "expense": body.expense}.get(
            kind
        )
        if payload is None:
            raise Invalid(f"missing the fields to change the {kind}")
        if remote:
            self.google.change_remote(entry_id, "update", payload.model_dump(mode="json"))
            shown = Event(id=entry_id, source="google", **payload.model_dump())
            return Saved(tool=body.tool, entry_id=entry_id,
                         message=f"Changed: {changes.label(Hit(kind, shown))}.")  # fmt: skip
        update = {"event": a.update_event, "reminder": a.update_reminder,
                  "expense": a.update_expense}[kind]  # fmt: skip
        done = update(entry_id, payload)
        return Saved(tool=body.tool, entry_id=entry_id,
                     message=f"Changed: {changes.label(Hit(kind, done))}.")  # fmt: skip

    def _plan_meal(self, data: MealIn | None) -> Saved:
        if data is None or self.food is None:
            raise Invalid("missing the fields for plan_meal")
        food = self.food.choose_by_name(data.date, data.meal, data.food)
        day = f"{DAY_NAMES[data.date.weekday()]} {data.date.day} {data.date:%b}"
        message = f"{day}, {data.meal}: {food.name}."
        return Saved(tool="plan_meal", entry_id=food.id, message=message)

    def _save_note(self, data: NoteIn) -> Saved:
        n = self.actions.add_note(data)
        return Saved(tool="add_note", entry_id=n.id, message=f"Noted: “{n.text}”.")

    # -- read tools ------------------------------------------------------------------------

    def guide_for(self, text: str) -> Guide | None:
        """The guide when a sentence is a greeting or a topic ("hi", "expenses"), else None. For
        the Ask bubble, which otherwise sends every question to Qwen; nothing is logged."""
        key = help_words.parse(text)
        if key is None:
            return None
        return guide.topic(key) if key in guide.BY_KEY else guide.welcome(self._me())

    def run_read(self, tool: str, args: dict) -> Result:
        """A read tool without a card, for fixed commands such as Telegram's /today."""
        if tool not in ANY_READ:
            raise Invalid(f"'{tool}' is not a read tool")
        return self._read(tool, args)

    def _read(self, tool: str, args: dict) -> Result:
        today = self._today()
        if tool == "estimate_meal":
            draft = self.food_photos.draft(str(args.get("draft"))) if self.food_photos else None
            if draft is None:
                raise Invalid("that estimate is no longer waiting; say it again")
            title = f"{draft.meal.capitalize()} for {draft.person}: about {draft.kcal} kcal"
            return Result(tool=tool, title=title, food=draft,
                          message="Check it and correct it, then log it.")  # fmt: skip
        if tool == "list_events":
            if args.get("start"):  # any period: the days were worked out in code
                start, end = (
                    Date.fromisoformat(str(args["start"])),
                    Date.fromisoformat(str(args["end"])),
                )
                title = str(args.get("label") or f"{start} – {end}")
                what = str(args.get("what") or "both")
            else:
                rng = str(args.get("range", "this week"))
                if rng == "today":
                    start = end = today
                elif rng == "tomorrow":
                    start = end = today + timedelta(days=1)
                elif rng == "next week":
                    start, end = week_bounds(today + timedelta(days=7), self.week_start)
                elif rng == "this week":
                    start, end = week_bounds(today, self.week_start)
                else:
                    raise ValueError(f"unknown range '{rng}'")
                title, what = RANGE_LABELS[rng], "both"
            if what not in ("both", "events", "reminders"):
                raise ValueError(f"unknown list '{what}'")
            events = agenda.between(self.store, start, end, today, what)  # type: ignore[arg-type]
            note = None
            if len(events) > MAX_LISTED:
                note = f"Showing the first {MAX_LISTED} of {len(events)}. Ask for a shorter period."
                events = events[:MAX_LISTED]
            if args.get("start") and what != "both":
                title = f"{'Reminders' if what == 'reminders' else 'Events'}, {title}"
            return Result(tool=tool, title=title, events=events, message=note)
        if tool == "expense_summary":
            period = str(args.get("period", "month"))
            if period not in ("today", "week", "month"):
                raise ValueError(f"unknown period '{period}'")
            expenses = self.store.expenses().items
            if period == "today":
                mine = [x for x in expenses if x.currency == self.currency]
                total = svc.period(mine, today, today)
            else:
                money = svc.money(today, expenses, self.currency, self.week_start)
                total = money.week if period == "week" else money.month
            when = "today" if period == "today" else f"this {period}"
            category = str(args.get("category") or "").strip().lower()
            title = f"Spent {when}"
            if category:
                rows = [c for c in total.by_category if c.category == category]
                amount = rows[0].total if rows else Decimal(0)
                total = total.model_copy(update={"total": amount, "by_category": rows})
                title = f"Spent on {category} {when}"
            return Result(tool=tool, title=title, summary=total, currency=self.currency)
        if tool == "get_briefing":
            return self._briefing(str(args.get("part", "all")))
        if tool == "product_stats":
            return self._product_stats(args)
        if tool == "list_grocery":
            if self.grocery is None:
                return Result(tool=tool, title="Shopping list", message="Groceries are not set up.")
            return Result(tool=tool, title="Shopping list", grocery=self.grocery.state())
        if tool == "check_mail":
            mail = self.google.mail() if self.google else Mail(connected=False)
            note = None if mail.connected else "Gmail is not connected. Connect it in Settings."
            return Result(
                tool=tool, title="Mail", mail=mail if mail.connected else None, message=note
            )
        if tool == "guide":
            key = str(args.get("topic") or "")
            shown = guide.topic(key) if key in guide.BY_KEY else guide.welcome(self._me())
            return Result(tool=tool, title=shown.greeting, guide=shown)
        if tool == "health_stats":
            if self.health is None:
                return Result(tool=tool, title="Health", message="Health is not set up.")
            start, end = Date.fromisoformat(args["start"]), Date.fromisoformat(args["end"])
            kind = args.get("kind") or None
            text = self.health.answer(str(args["person"]), kind, start, end, str(args["label"]))
            return Result(tool=tool, title="Health", message=text)
        if tool == "find_route":
            found = self._planned.get(str(args.get("id", "")))
            if found is None:
                return Result(tool=tool, title="Route", message="Ask for that route again.")
            return Result(tool=tool, title=f"To {found.end}", routes=found)
        if tool == "read_mail":
            msg = self._opened.get(str(args.get("id", "")))
            if msg is None:
                return Result(tool=tool, title="Email", message="Ask for that email again.")
            return Result(tool=tool, title=f"Email from {msg.sender}", email=msg)
        if tool == "web_search":
            query = str(args.get("query", "")).strip()
            return Result(tool=tool, title="Web search", search=query)
        # ask_assistant
        question = str(args.get("question", "")).strip()
        return Result(tool="ask_assistant", title="Question", ask=question)

    def _briefing(self, part: str) -> Result:
        now = self.clock()
        messages = []
        weather = self.weather.cached(now) if part in ("weather", "all") else None
        if part == "weather" and weather is None:
            messages.append("No weather yet; it is fetched every 30 minutes.")
        news = None
        if part in ("news", "all") and self.briefing:
            cached = self.briefing.news.cached(now)
            news = cached.items[:5] if cached else None
            if news is None:
                messages.append("No news yet; headlines are fetched every hour.")
        if part in ("dinner", "all") and self.briefing:
            today = self.briefing.today()
            dinner = today.dinner if today and today.dinner else self.briefing.suggest_dinner()
            messages.append(dinner.line if dinner else "Add dinner ideas to preferences.md.")
        titles = {"weather": "Weather", "news": "News", "dinner": "Dinner"}
        return Result(tool="get_briefing", title=titles.get(part, "Briefing"), weather=weather,
                      news=news, message=" ".join(messages) or None)  # fmt: skip
