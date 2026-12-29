"""Examples for training a local model later (a LoRA for Qwen): kept on the Pi, never sent.

Every sentence, what was chosen for it (by code, Needle or the frontier model), and how it ended
go to <data>/training/examples.jsonl, one event per line, joined by the command id:

- "example": the sentence, the model's proposed calls, the decisions code made of them.
- "answer": for a question answered in words, the messages the model saw (with the facts from
  the person's files) and the answer.
- "outcome": a card's Yes (with the fields as saved, after any correction) or Cancel.
- "rating": the person's 👍 or 👎. Only asked for sentences not rated before.

What an email says is never kept here (only that one was asked for). scripts/export_training.py
turns the events into training files; nothing here trains anything yet.
"""

import json
import re
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

# The result of these needs no rating: the guide is fixed text, a meal estimate and a route
# have their own buttons.
NOT_RATED = {"guide", "estimate_meal", "find_route"}
# These show what an email says: the example is kept, never the email.
MAIL_TOOLS = {"check_mail", "read_mail", "draft_mail"}
KEEP_IDS = 300
MAX_ANSWER = 4000
MAX_CONTEXT = 20000


def same(text: str) -> str:
    """A sentence as compared for "rated before": case, spaces and end marks do not count."""
    return re.sub(r"[\s.!?,;:]+", " ", text.casefold()).strip()


class TrainingSet:
    def __init__(self, path: Path, clock: Callable[[], datetime]):
        self.path, self.clock = path, clock
        self._lock = threading.Lock()
        self._rated: set[str] | None = None  # sentences rated before, read once
        self._texts: dict[str, str] = {}  # command id -> sentence, for the latest ones
        self._mail: set[str] = set()  # command ids whose answer may show an email

    def _append(self, record: dict) -> None:
        record = {"at": self.clock().isoformat(timespec="seconds"), **record}
        line = json.dumps(record, default=str, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def events(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def _rated_texts(self) -> set[str]:
        if self._rated is None:
            events = self.events()
            texts = {e.get("id"): e.get("text", "") for e in events if e.get("kind") == "example"}
            self._rated = {same(texts.get(e.get("id"), "")) for e in events
                           if e.get("kind") == "rating"} - {""}  # fmt: skip
        return self._rated

    # -- what is kept --------------------------------------------------------------------------

    def example(self, command_id: str, text: str, channel: str, source: str, model: str,
                calls: list[dict], decisions: list[dict], shown: list[str]) -> None:  # fmt: skip
        self._texts[command_id] = text
        while len(self._texts) > KEEP_IDS:
            self._texts.pop(next(iter(self._texts)))
        if any(d.get("tool") in MAIL_TOOLS for d in decisions):
            self._mail.add(command_id)
        self._append({"kind": "example", "id": command_id, "channel": channel, "text": text,
                      "source": source, "model": model, "calls": calls,
                      "decisions": decisions, "shown": shown})  # fmt: skip

    def answer(self, command_id: str, messages: list[dict], answer: str, model: str) -> None:
        """A question answered in words. Only for a command kept here, and never for one that
        could show an email."""
        if command_id not in self._texts or command_id in self._mail or not answer.strip():
            return
        kept = [{"role": m.get("role"), "content": str(m.get("content", ""))[:MAX_CONTEXT]}
                for m in messages]  # fmt: skip
        self._append({"kind": "answer", "id": command_id, "model": model, "messages": kept,
                      "answer": answer[:MAX_ANSWER]})  # fmt: skip

    def outcome(self, command_id: str, tool: str, result: str, fields: dict | None = None) -> None:
        if tool in MAIL_TOOLS:
            fields = {}  # a draft's words are an email
        self._append({"kind": "outcome", "id": command_id, "tool": tool, "result": result,
                      "fields": fields or {}})  # fmt: skip

    def rate(self, command_id: str, good: bool, channel: str) -> bool:
        """False for a command that is not known (too old, or not kept)."""
        text = self._texts.get(command_id)
        if text is None:
            found = [e for e in self.events() if e.get("kind") == "example"
                     and e.get("id") == command_id]  # fmt: skip
            if not found:
                return False
            text = found[-1].get("text", "")
        self._append({"kind": "rating", "id": command_id, "good": good, "channel": channel})
        self._rated_texts().add(same(text))
        return True

    # -- asking for a rating -----------------------------------------------------------------

    def wants_rating(self, text: str, tools: list[str]) -> bool:
        """A 👍/👎 is asked for an answer (not a card: Yes and Cancel say it already) to a
        sentence not rated before."""
        if not tools or any(t in NOT_RATED for t in tools):
            return False
        return same(text) not in self._rated_texts()

    def export(self) -> tuple[list[dict], list[dict]]:
        """(routing samples, answer samples), each with a label: "good" (👍, or a card's Yes),
        "bad" (👎, or Cancel) or "unrated". The trainer later picks what to use."""
        events = self.events()
        by_id: dict[str, dict] = {}
        for e in events:
            one = by_id.setdefault(str(e.get("id")), {"outcomes": [], "rating": None})
            if e.get("kind") in ("example", "answer"):
                one[e["kind"]] = e
            elif e.get("kind") == "outcome":
                one["outcomes"].append(e)
            elif e.get("kind") == "rating":
                one["rating"] = e.get("good")  # the last one counts

        def label(one: dict) -> str:
            if one["rating"] is not None:
                return "good" if one["rating"] else "bad"
            results = [o.get("result") for o in one["outcomes"]]
            if "confirmed" in results:
                return "good"
            return "bad" if results else "unrated"

        routes, answers = [], []
        for command_id, one in by_id.items():
            ex = one.get("example")
            if ex is None:
                continue
            calls = ex.get("calls") or [
                {"name": d.get("tool"), "arguments": d.get("args")}
                for d in ex.get("decisions") or [] if d.get("tool")
            ]  # fmt: skip
            saved = [o.get("fields") for o in one["outcomes"] if o.get("result") == "confirmed"]
            routes.append({"id": command_id, "label": label(one), "source": ex.get("source"),
                           "model": ex.get("model"), "text": ex.get("text"), "calls": calls,
                           "decisions": ex.get("decisions"), "saved": saved})  # fmt: skip
            if ans := one.get("answer"):
                messages = [*ans.get("messages", []),
                            {"role": "assistant", "content": ans.get("answer", "")}]  # fmt: skip
                answers.append({"id": command_id, "label": label(one), "model": ans.get("model"),
                                "messages": messages})  # fmt: skip
        return routes, answers

    def counts(self) -> dict[str, int]:
        events = self.events()
        kinds = [e.get("kind") for e in events]
        ratings = [e for e in events if e.get("kind") == "rating"]
        return {
            "examples": kinds.count("example"),
            "answers": kinds.count("answer"),
            "outcomes": kinds.count("outcome"),
            "good": sum(1 for r in ratings if r.get("good")),
            "bad": sum(1 for r in ratings if not r.get("good")),
        }
