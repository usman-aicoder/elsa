"""An optional frontier model (Anthropic or OpenAI), used only when the person switches it on in
Settings. Once on, it is the one used: a failure is shown to the person, never hidden by the
local model (switching it off brings Needle and Qwen back). It can replace Needle for reading a
sentence into a call, and Qwen for answering questions about the person's own data. It only ever
*proposes*: the answer goes through the same decision code, cards and Actions as Needle's, so it
cannot save, change or delete anything itself.

Anything sent here leaves the home network, so each use is its own switch (both off by default).
The key is read from secrets.json per request and never logged or put in an error message.
"""

import base64
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from app.ai import receipt_reader as reader
from app.ai.tools import build_tools
from app.services.secrets import SecretStore

log = logging.getLogger(__name__)

KEY_NAME = "frontier_api_key"
CONFIG_NAME = "frontier_config"
PROVIDERS = {
    "anthropic": {"label": "Anthropic (Claude)", "model": "claude-haiku-5-5"},
    "openai": {"label": "OpenAI (GPT)", "model": "gpt-4.1-mini"},
}
# What a frontier model "knows" about its own certainty is not a number; a fixed middle value
# lets reads run without a card but keeps notes behind a card (they auto-save from 0.7).
CONFIDENCE = 0.65
TIMEOUT = httpx.Timeout(60.0, connect=5.0)
# Needle's router prompt says "no call" for anything it cannot do. A frontier model can do more:
# it sends every question about the person's data to ask_assistant, where the facts are written
# by code from the Pi's files (any month, comparisons, family, food, mail) and it answers them.
ROUTER = (
    "You are the command router of Elsa, a personal assistant whose data (calendar, "
    "reminders, expenses, notes, family, birthdays, mail, food plan) is stored on the user's "
    "Raspberry Pi. Map the request to exactly one declared call. Copy titles, messages, notes "
    "and date or time phrases verbatim; never rephrase or resolve them. Do not guess missing "
    "values. Any question about the user's own data, including a month or date range other "
    "than today, this week or this month, a comparison, or a bare phrase like 'expenses in "
    "october', is ask_assistant with the question copied verbatim. Use expense_summary or "
    "list_events only when the request is exactly one of their listed periods. Use web_search "
    "only for public facts that cannot be in the user's data. Changing and deleting are handled "
    "elsewhere: return no call for them, and for negated or unclear requests."
)


JUDGE = (
    "You check one decision of Elsa, a personal assistant. Elsa can add events, reminders, "
    "expenses and notes, plan meals in a food plan, edit the shopping list, and change or delete "
    "things that already exist. Say whether the chosen call really does what the user asked. "
    "A request to change, modify, edit or replace something that already exists does not fit a "
    "call that adds something new or only reads. A sentence about a meal does not fit a note "
    "unless the user asked for a note. Answer with JSON only."
)

RECEIPT_SYSTEM = (
    "You read shop receipts for a personal assistant. Answer with one JSON object and nothing "
    "else. Copy item names as printed. Never invent an item or a price; if a value is not "
    "on the receipt use null."
)
RECEIPT_ASK = (
    "Read this receipt. Return JSON: "
    '{{"store": string, "date": "YYYY-MM-DD" or null, "total": number (what was paid), '
    '"currency": "ISO code", "items": [{{"name": string, "qty": number, "amount": number '
    "(the line total; negative for a discount or return), "
    '"category": one of: {categories}}}]}}. '
    "Use the receipt's own decimal separator correctly (a comma is a decimal point in "
    "Swedish). The usual currency is {currency}; today is {today}."
)


def receipt_from_json(text: str, today: date, currency: str) -> reader.Parsed:
    """The model's JSON as a Parsed receipt; anything off becomes a warning or an error."""
    found = re.search(r"\{.*\}", text, re.S)
    try:
        raw = json.loads(found.group(0)) if found else None
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        raise FrontierError("The model's answer was not a readable receipt.", "error") from exc

    def number(value: object) -> Decimal | None:
        try:
            return Decimal(str(value)).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            return None

    out = reader.Parsed(store=reader.clean_name(str(raw.get("store") or ""))[:50])
    try:
        out.day = date.fromisoformat(str(raw.get("date")))
    except ValueError:
        out.day = None
    if out.day and not (today - timedelta(days=365 * 5) <= out.day <= today + timedelta(days=1)):
        out.day = None
    out.total = number(raw.get("total"))
    code = str(raw.get("currency") or "").upper()
    out.currency = code if re.fullmatch(r"[A-Z]{3}", code) else None
    for row in raw.get("items") or []:
        if not isinstance(row, dict):
            continue
        amount, name = number(row.get("amount")), reader.clean_name(str(row.get("name") or ""))
        if amount is None or not name:
            continue
        qty = number(row.get("qty")) or Decimal(1)
        out.items.append(reader.Line(name, qty if qty > 0 else Decimal(1), amount,
                                     str(row.get("category") or "").strip().lower()))  # fmt: skip
    return reader.finish(out, currency)


FOOD_SYSTEM = (
    "You estimate the food in a photo for a family's health log. Answer with one JSON object and "
    "nothing else. Be realistic about portion sizes; when unsure, say so in the note. Never "
    "invent food that is not visible."
)
FOOD_ASK = (
    "What food is in this photo, and about how many calories? Return JSON: "
    '{"food": true or false (false if there is no food or drink), "items": [{"name": short '
    'English name, "portion": like "1 plate" or "250 g", "kcal": number}], "kcal": total number, '
    '"protein_g": number, "carbs_g": number, "fat_g": number, "note": one short sentence about '
    "what is uncertain}."
)
FOOD_WORDS_SYSTEM = (
    "You estimate the calories of food a person describes in words, for a family's health log. "
    "Answer with one JSON object and nothing else. Use the portion they give; otherwise a usual "
    "home portion (the family cooks South Asian and Swedish food). Never add food they did not "
    "name."
)
FOOD_WORDS_ASK = (
    "The person ate: {food}. About how many calories is that? Return JSON: "
    '{{"food": true or false (false if this is not food or drink), "items": [{{"name": short '
    'English name, "portion": like "1 slice" or "1 cup", "kcal": number}}] (one item per food '
    'named), "kcal": total number, "protein_g": number, "carbs_g": number, "fat_g": number, '
    '"note": one short sentence about what is uncertain}}.'
)
PLAN_SYSTEM = (
    "You plan a family's meals for a week: healthy, varied, and mostly the dishes they already "
    "eat. Answer with one JSON object and nothing else. Respect every household rule you are "
    "given (for example food they never eat, or a fixed dish on a given day)."
)


class FrontierError(Exception):
    """The message is written for the user and never contains the key."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # no_key | bad_key | offline | rate_limited | error


class Frontier:
    def __init__(self, http: httpx.AsyncClient, secrets: SecretStore):
        self.http, self.secrets = http, secrets
        self.last_first_token_ms: int | None = None
        self._no_reasoning: set[str] = set()  # OpenAI models that need reasoning_effort "none"

    # -- settings --------------------------------------------------------------------------

    def config(self) -> dict:
        try:
            data = json.loads(self.secrets.get(CONFIG_NAME) or "{}")
        except ValueError:
            data = {}
        provider = data.get("provider") if data.get("provider") in PROVIDERS else "anthropic"
        return {
            "provider": provider,
            "model": str(data.get("model") or PROVIDERS[provider]["model"]),
            "commands": bool(data.get("commands")),
            "answers": bool(data.get("answers")),
            "receipts": bool(data.get("receipts")),
            "food_photos": bool(data.get("food_photos")),
            "food_plan": bool(data.get("food_plan")),
        }

    def save_config(
        self,
        provider: str,
        model: str,
        commands: bool,
        answers: bool,
        receipts: bool = False,
        food_photos: bool = False,
        food_plan: bool = False,
    ) -> None:
        data = {"provider": provider, "model": model, "commands": commands, "answers": answers,
                "receipts": receipts, "food_photos": food_photos,
                "food_plan": food_plan}  # fmt: skip
        self.secrets.set(CONFIG_NAME, json.dumps(data))

    def forget(self) -> None:
        self.secrets.delete(KEY_NAME)
        self.secrets.delete(CONFIG_NAME)

    @property
    def has_key(self) -> bool:
        return bool(self.secrets.get(KEY_NAME))

    @property
    def commands_on(self) -> bool:
        return self.has_key and self.config()["commands"]

    @property
    def answers_on(self) -> bool:
        return self.has_key and self.config()["answers"]

    @property
    def receipts_on(self) -> bool:
        return self.has_key and self.config()["receipts"]

    @property
    def food_photos_on(self) -> bool:
        return self.has_key and self.config()["food_photos"]

    @property
    def food_plan_on(self) -> bool:
        return self.has_key and self.config()["food_plan"]

    # -- the two providers -----------------------------------------------------------------

    async def _call(
        self,
        system: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        max_tokens: int = 400,
        temperature: float = 0.2,
    ) -> tuple[str, list[dict]]:
        """(text, tool calls as {"name", "arguments"}). `messages` carry only user turns."""
        key = self.secrets.get(KEY_NAME)
        if not key:
            raise FrontierError("Add the frontier model's API key in Settings.", "no_key")
        cfg = self.config()
        if cfg["provider"] == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            # (no temperature: some newer models refuse the setting)
            body: dict = {"model": cfg["model"], "max_tokens": max_tokens, "system": system,
                          "messages": messages}  # fmt: skip
            if tools:
                body["tools"] = [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "input_schema": t["parameters"],
                    }  # fmt: skip
                    for t in tools
                ]
        else:
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {key}"}
            body = {"model": cfg["model"], "max_completion_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system}, *messages]}  # fmt: skip
            if tools:
                body["tools"] = [{"type": "function", "function": t} for t in tools]
        if cfg["provider"] == "openai" and tools and cfg["model"] in self._no_reasoning:
            body["reasoning_effort"] = "none"
        try:
            resp = await self.http.post(url, json=body, headers=headers, timeout=TIMEOUT)
            if (cfg["provider"] == "openai" and tools and resp.status_code == 400
                    and "reasoning_effort" in resp.text
                    and "reasoning_effort" not in body):  # fmt: skip
                # Some models refuse function tools while they "reason" by default. Routing a
                # sentence needs no reasoning, so ask again with it off (and remember that).
                self._no_reasoning.add(cfg["model"])
                body["reasoning_effort"] = "none"
                resp = await self.http.post(url, json=body, headers=headers, timeout=TIMEOUT)
        except httpx.ConnectError as exc:
            raise FrontierError("The frontier model can't be reached (no internet?).",
                                "offline") from exc  # fmt: skip
        except httpx.TimeoutException as exc:
            raise FrontierError("The frontier model took too long to answer.", "error") from exc
        except httpx.HTTPError as exc:
            raise FrontierError(f"The frontier model is not available ({type(exc).__name__}).",
                                "error") from exc  # fmt: skip
        if resp.status_code == 401:
            why = _reason(resp, key)
            raise FrontierError(f"The provider did not accept this API key ({why}).", "bad_key")
        if resp.status_code == 403:  # a good key without access to that model also lands here
            why = _reason(resp, key)
            raise FrontierError(f"The provider says no: {why}. Check the key and the model.",
                                "bad_key")  # fmt: skip
        if resp.status_code == 429:
            raise FrontierError("The provider says too many requests (or the credit is used up).",
                                "rate_limited")  # fmt: skip
        if resp.status_code >= 400:
            raise FrontierError(f"The provider refused the request: {_reason(resp, key)}", "error")
        try:
            return _parse(cfg["provider"], resp.json())
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise FrontierError("The provider's answer was not in the expected shape.",
                                "error") from exc  # fmt: skip

    # -- what Elsa uses ------------------------------------------------------------------

    async def propose(self, text: str, categories: list[str]) -> tuple[dict, int]:
        """A sentence read into a call, in Needle's response shape (app.ai.decision.decide)."""
        start = time.monotonic()
        said, calls = await self._call(
            ROUTER,
            [{"role": "user", "content": text}],
            tools=build_tools(categories),
            temperature=0.0,
        )
        ms = round((time.monotonic() - start) * 1000)
        if not calls:
            reply = {"type": "text", "function_calls": [], "confidence": 0.0, "needle_calls": []}
            return reply | {"reasoning": said[:200]}, ms
        reply = {"type": "call", "function_calls": calls, "needle_calls": calls}
        return reply | {"confidence": CONFIDENCE, "reasoning": "frontier model",
                        "validation": {}}, ms  # fmt: skip

    async def route(self, text: str, tools: list[dict]) -> tuple[dict, int]:
        """Model-first: a sentence read into calls from every tool (app.ai.model_tools), in
        Needle's response shape. Only proposals: code turns each call into a decision."""
        from app.ai.model_tools import ROUTER as ALL_ROUTER

        start = time.monotonic()
        said, calls = await self._call(ALL_ROUTER, [{"role": "user", "content": text}],
                                       tools=tools, temperature=0.0)  # fmt: skip
        ms = round((time.monotonic() - start) * 1000)
        if not calls:
            reply = {"type": "text", "function_calls": [], "confidence": 0.0, "needle_calls": []}
            return reply | {"reasoning": said[:200]}, ms
        reply = {"type": "call", "function_calls": calls, "needle_calls": calls}
        return reply | {"confidence": CONFIDENCE, "reasoning": "frontier model (every sentence)",
                        "validation": {}}, ms  # fmt: skip

    async def judge(self, text: str, tool: str, args: dict, concern: str) -> tuple[bool, str]:
        """A second opinion on a choice code doubted: (does it fit the sentence, what to ask the
        person if not). Only a proposal: a "fits" keeps the choice, which still shows as a card."""
        ask = (
            f"The user said: {text!r}\n"
            f"Elsa chose the call {tool} with {json.dumps(args)}.\n"
            f"A rule doubts this because: {concern}\n"
            'Reply with JSON only: {"fits": true or false, "ask": "one short question for the '
            'user if it does not fit"}.'
        )
        said, _ = await self._call(JUDGE, [{"role": "user", "content": ask}], max_tokens=200,
                                   temperature=0.0)  # fmt: skip
        found = re.search(r"\{.*\}", said, re.S)
        try:
            raw = json.loads(found.group(0)) if found else None
        except ValueError:
            raw = None
        if not isinstance(raw, dict) or not isinstance(raw.get("fits"), bool):
            raise FrontierError("The model's second opinion was not readable.", "error")
        return raw["fits"], str(raw.get("ask") or "")[:300]

    async def translate_products(
        self, names: list[str], labels: list[str]
    ) -> dict[str, tuple[str, str]]:
        """English names and labels for receipt lines the dictionary does not know. Only the
        printed names are sent (no pictures, no amounts, no shop), and only when asked."""
        ask = (
            "Receipt lines from a Swedish shop. For each, give a short English product name "
            f"(no brand, no size) and one label from: {', '.join(labels)}.\n"
            'Reply with JSON only: {"items": [{"printed": "<line exactly as given>", '
            '"english": "...", "label": "..."}]}.\nLines:\n' + "\n".join(f"- {n}" for n in names)
        )
        said, _ = await self._call(
            "You translate Swedish grocery receipt lines to English. Answer with JSON only.",
            [{"role": "user", "content": ask}], max_tokens=3000, temperature=0.0,
        )  # fmt: skip
        found = re.search(r"\{.*\}", said, re.S)
        try:
            raw = json.loads(found.group(0)) if found else None
        except ValueError:
            raw = None
        if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
            raise FrontierError("The model's translation was not readable.", "error")
        out: dict[str, tuple[str, str]] = {}
        for row in raw["items"]:
            if not isinstance(row, dict):
                continue
            printed, english = str(row.get("printed") or ""), str(row.get("english") or "")
            label = str(row.get("label") or "").strip().lower()
            if printed in names and english.strip() and label in labels:
                out[printed] = (" ".join(english.replace("|", " ").split()).lower()[:60], label)
        return out

    async def stream(
        self, messages: list[dict], max_tokens: int = 1200, temperature: float = 0.2
    ) -> AsyncIterator[str]:
        """Same shape as app.ai.llm_adapter.LLM.stream (the answer arrives in one piece)."""
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        start = time.monotonic()
        text, _ = await self._call(system, turns, max_tokens=max_tokens, temperature=temperature)
        self.last_first_token_ms = round((time.monotonic() - start) * 1000)
        if text:
            yield text

    async def read_receipt(
        self, data: bytes, media_type: str, categories: list[str], today: date, currency: str
    ) -> reader.Parsed:
        """The frontier model looks at the receipt (a picture or a PDF) and returns what it
        reads. Only a proposal: Elsa's own checks (app.ai.receipt_reader.finish) and the
        person's confirmation come after. The picture leaves the home network."""
        encoded = base64.b64encode(data).decode("ascii")
        pdf = media_type == "application/pdf"
        if self.config()["provider"] == "anthropic":
            block = {
                "type": "document" if pdf else "image",
                "source": {"type": "base64", "media_type": media_type, "data": encoded},
            }
        elif pdf:
            block = {
                "type": "file",
                "file": {
                    "filename": "receipt.pdf",
                    "file_data": f"data:{media_type};base64,{encoded}",
                },
            }
        else:
            block = {
                "type": "image_url",
                "image_url": {"url": f"data:{media_type};base64,{encoded}"},
            }
        ask = RECEIPT_ASK.format(categories=", ".join(categories) or "groceries, other",
                                 currency=currency, today=today.isoformat())  # fmt: skip
        content = [block, {"type": "text", "text": ask}]
        text, _ = await self._call(RECEIPT_SYSTEM, [{"role": "user", "content": content}],
                                   max_tokens=3000, temperature=0.0)  # fmt: skip
        return receipt_from_json(text, today, currency)

    def _image(self, data: bytes, media_type: str) -> dict:
        encoded = base64.b64encode(data).decode("ascii")
        if self.config()["provider"] == "anthropic":
            source = {"type": "base64", "media_type": media_type, "data": encoded}
            return {"type": "image", "source": source}
        return {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}}

    async def read_food(self, data: bytes, media_type: str, hint: str = "") -> dict:
        """What is on the plate and about how many calories: a proposal the person checks and
        corrects before it is saved. The photo leaves the home network (only when switched on)."""
        ask = FOOD_ASK + (f" The person said: {hint[:200]!r}." if hint else "")
        content = [self._image(data, media_type), {"type": "text", "text": ask}]
        text, _ = await self._call(FOOD_SYSTEM, [{"role": "user", "content": content}],
                                   max_tokens=800, temperature=0.0)  # fmt: skip
        return _json_object(text, "The model's calorie estimate was not readable.")

    async def read_food_words(self, food: str) -> dict:
        """The same estimate from a meal said in words ("fried egg, two brown slices, milk
        tea"): only those words leave the home network (when food photos are switched on)."""
        ask = FOOD_WORDS_ASK.format(food=repr(food[:200]))
        text, _ = await self._call(FOOD_WORDS_SYSTEM, [{"role": "user", "content": ask}],
                                   max_tokens=800, temperature=0.0)  # fmt: skip
        return _json_object(text, "The model's calorie estimate was not readable.")

    async def plan_week(self, ask: str) -> dict:
        """A week of meals as JSON, from what code wrote into `ask` (the dish list, the
        household's notes and goals). Only a proposal: code checks it and the person accepts it."""
        text, _ = await self._call(PLAN_SYSTEM, [{"role": "user", "content": ask}],
                                   max_tokens=6000, temperature=0.4)  # fmt: skip
        return _json_object(text, "The model's week plan was not readable.")

    async def test(self) -> str:
        ask = [{"role": "user", "content": "Say ok."}]
        text, _ = await self._call("Reply with one short word.", ask, max_tokens=20)
        return f"Connected: {self.config()['model']} answered “{text.strip()[:40] or 'ok'}”."


def _json_object(text: str, problem: str) -> dict:
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        raw = json.loads(found.group(0)) if found else None
    except ValueError:
        raw = None
    if not isinstance(raw, dict):
        raise FrontierError(problem, "error")
    return raw


def _parse(provider: str, data: dict) -> tuple[str, list[dict]]:
    if provider == "anthropic":
        blocks = data["content"]
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        calls = [
            {"name": b["name"], "arguments": b.get("input") or {}}
            for b in blocks
            if b.get("type") == "tool_use"
        ]
        return text.strip(), calls
    message = data["choices"][0]["message"]
    calls = []
    for c in message.get("tool_calls") or []:
        raw = c["function"].get("arguments") or "{}"
        calls.append({"name": c["function"]["name"], "arguments": json.loads(raw)})
    return (message.get("content") or "").strip(), calls


def _reason(resp: httpx.Response, key: str) -> str:
    """The provider's own short message (e.g. an unknown model), without the key."""
    try:
        err = resp.json().get("error")
    except (ValueError, AttributeError):
        return f"error {resp.status_code}"
    if isinstance(err, dict):
        err = err.get("message")
    text = str(err).replace(key, "…")[:160] if err else ""
    return text or f"error {resp.status_code}"
