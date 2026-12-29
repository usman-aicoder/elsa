"""Words for Telegram: how cards, results and the morning briefing read as plain chat text.

Plain text only. Phone numbers and circle notes are never in these texts (they are not in the
briefing or in Result either)."""

import re
from datetime import date

from app.services.briefing import Briefing
from app.services.commands import Card, Refusal, Result, Saved
from app.services.receipts import Committed, Draft
from app.services.routes import Routes
from app.storage.models import Event

HELP = (
    "I'm Elsa. Write to me like in the Ask bubble:\n"
    "• “Remind me tomorrow at 9 to call the plumber”\n"
    "• “Spent 240 on groceries”\n"
    "• “What's on this week?”\n"
    "• “How much did I spend this month?”\n"
    "• “What reminders do I have next week?” or “events in January”\n"
    "• “Search the web for …”\n"
    "• “What should we buy?” or “add milk to the shopping list”\n"
    "• “Read the email from Lina” or “draft an email to Lina saying I'll be late” (if "
    "Gmail is allowed for this chat; a draft is saved in Gmail, never sent)\n"
    "• “Health setup”: a few questions for your health details, goals and daily reminders "
    "(meals, water and a short break every hour, a walk, the day's report card at night; 💤 "
    "snoozes them); again any time to change them. Then “my weight is 82 kg”, "
    "“drank 2 glasses of water” or “how am I doing?”\n"
    "• “Breakfast: fried egg, two brown slices, milk tea” or a photo of the food: calories "
    "estimated (when food photos are on), checked by you, then Save\n\n"
    "You can also send a voice message (up to 30 seconds); I write down what I heard first.\n"
    "Send a photo or PDF of a receipt and I read the items (send it as a file for the sharpest "
    "reading). It can become a new expense or go on one you already have.\n"
    "To remove a receipt: “remove the receipt of my last expense”.\n"
    "Anything that saves something comes back with Yes / Cancel buttons first.\n"
    "You can also change or delete: “delete the dentist event”, “move the dentist to 10:30”, "
    "“change the last expense to 300”. I show which one first.\n\n"
    "/briefing  today's briefing\n"
    "/today  what is on today\n"
    "/groceries  the shopping list and what to buy\n"
    "/healthsetup  your health details and goals\n"
    "/help  the topics, with buttons\n"
    "/examples  this message"
)
CALORIES_HOW = (
    "Tell me what you ate, like “breakfast: fried egg, two brown slices, milk tea”, and I'll "
    "estimate it; or the kcal, like “I ate 400 kcal for breakfast”; or send a photo of the food."
)


def plain(text: str) -> str:
    """A model's answer as plain chat text: Telegram shows Markdown's ** and # as they are."""
    bold = re.compile(r"\*\*(.+?)\*\*|__(.+?)__", re.S)
    text = bold.sub(lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"(?m)^ {0,3}#{1,6}[ \t]+", "", text)  # headings
    text = re.sub(r"(?m)^([ \t]*)[-*][ \t]+", r"\1• ", text)  # bullet lists
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def event_line(e: Event, today: date | None = None) -> str:
    if e.all_day or e.start is None:
        when = "all day"
    elif e.end:
        when = f"{e.start:%H:%M}–{e.end:%H:%M}"
    else:
        when = f"{e.start:%H:%M}"
    day = ""
    if today is None or e.date != today:
        day = f"{e.date:%a} {e.date.day} {e.date:%b} "
    place = f", {e.place}" if e.place else ""
    people = f" (with {', '.join(e.people)})" if e.people else ""
    return f"• {day}{when}  {e.title}{place}{people}"


def result_text(r: Result, today: date | None = None) -> str:
    """A finished read tool. ask / search are not here: they need a Qwen or web answer first."""
    parts: list[str] = []
    if r.events is not None:
        parts.append(f"{r.title}:" if r.events else f"{r.title}: nothing planned.")
        parts += [event_line(e, today) for e in r.events]
    if r.summary is not None:
        cur = r.currency or ""
        parts.append(f"{r.title}: {r.summary.total} {cur}".strip())
        parts += [f"• {c.category}: {c.total} {cur}".strip() for c in r.summary.by_category]
    if r.weather is not None:
        w = r.weather
        today_w = w.daily[0] if w.daily else None
        line = f"Weather in {w.location}: {w.current.temperature_c:.0f}°C, {w.current.description}"
        if today_w:
            line += f". Today {today_w.min_c:.0f}° to {today_w.max_c:.0f}°"
        parts.append(line)
    if r.news:
        parts.append("Headlines:")
        parts += [f"• {n.title}" for n in r.news]
    if r.grocery is not None:
        parts.append(grocery_text(r.grocery))
    if r.mail is not None:
        parts.append(f"Unread mail: {r.mail.unread}")
        parts += [f"• {m.sender}: {m.subject}" for m in r.mail.items[:5]]
    if r.email is not None:
        e = r.email
        when = f"{e.at:%a} {e.at.day} {e.at:%b} {e.at:%H:%M}" if e.at else ""
        who = f"{e.sender} <{e.address}>" if e.address and e.address != e.sender else e.sender
        parts += [f"✉ {e.subject}", f"From: {who}" + (f" · {when}" if when else ""), "",
                  e.text or "(no text)"]  # fmt: skip
        if e.cut:
            parts.append("… (shortened: open Gmail for the rest)")
    if r.message:
        parts.append(r.message)
    return "\n".join(parts) or f"{r.title}: nothing to show."


def _qty(q) -> str:
    return f" ×{q.normalize():f}" if q != 1 else ""


def grocery_text(g) -> str:
    """The shopping list and the suggestions, as a chat message."""
    open_items = [i for i in g.items if i.status == "open"]
    lines = ["🛒 Shopping list:" if open_items else "🛒 Your shopping list is empty."]
    label = None
    for i in sorted(open_items, key=lambda x: (x.group, x.label)):
        if i.label != label:
            label = i.label
            lines.append(f"{label.capitalize()}:")
        shop = f", {i.shop}" if i.shop else ""
        lines.append(f"• {i.name}{_qty(i.qty)}" + (f"  ({i.note}{shop})" if i.note else ""))
    if g.suggestions:
        lines += ["", "Suggested for this week, from your receipts and the food plan:"]
        label = None
        for s in g.suggestions:
            if s.label != label:
                label = s.label
                lines.append(f"{label.capitalize()}:")
            price = f", about {s.price} kr" if s.price else ""
            shop = f", {s.shop}" if s.shop else ""
            lines.append(f"• {s.name}{_qty(s.qty)}  ({s.note}{price}{shop})")
    lines += ["", g.info.message]
    lines.append("Say “add milk to the list”, “take milk off the list” or “never suggest milk”.")
    return "\n".join(lines)


_ICON = {"walk": "🚶", "bus": "🚌", "metro": "🚇", "train": "🚆", "tram": "🚋", "boat": "⛴",
         "taxi": "🚕"}  # fmt: skip
_MODE_WORD = {"bus": "bus", "metro": "metro", "train": "train", "tram": "tram", "boat": "boat",
              "taxi": "taxi"}  # fmt: skip


def _changes(n: int) -> str:
    return "direct" if n == 0 else f"{n} change{'s' if n != 1 else ''}"


def routes_text(r: Routes) -> str:
    head = f"🗺 To {r.end} from {r.start}, {r.asked}:"
    if r.event:
        head = f"🗺 To {r.event} from {r.start}, {r.asked}:"
    lines = [head]
    for n, o in enumerate(r.options, start=1):
        lines.append(f"{n}) {o.depart:%H:%M} → {o.arrive:%H:%M}  ({o.minutes} min, "
                     f"{_changes(o.changes)})  {o.summary}")  # fmt: skip
    if r.note:
        lines.append(r.note)
    lines.append("Pick one for the steps.")
    return "\n".join(lines)


def route_steps_text(r: Routes, o) -> str:
    lines = [f"{o.depart:%H:%M} → {o.arrive:%H:%M}, {o.minutes} min ({_changes(o.changes)})"]
    for leg in o.legs:
        if leg.mode == "walk":
            lines.append(f"🚶 Walk {leg.minutes} min to {leg.end}")
            continue
        towards = f" towards {leg.direction}" if leg.direction else ""
        platform = f" (platform {leg.platform})" if leg.platform else ""
        lines.append(f"{_ICON.get(leg.mode, '•')} {leg.depart:%H:%M} {_MODE_WORD[leg.mode]} "
                     f"{leg.line}{towards} from {leg.start}{platform} → {leg.end} "
                     f"{leg.arrive:%H:%M}")  # fmt: skip
    lines.append(f"Leave by {o.depart:%H:%M}. Times are SL's live times.")
    return "\n".join(lines)


def food_text(d) -> str:
    """A calorie estimate from a food photo or a meal said in words, to check before it is
    logged."""
    lines = [f"🍽 {d.meal.capitalize()} for {d.person}, about {d.kcal} kcal:"]
    lines += [f"• {i.name}" + (f" ({i.portion})" if i.portion else "") + f": {i.kcal} kcal"
              for i in d.items]  # fmt: skip
    macros = [f"{label} {v} g" for label, v in (("protein", d.protein_g), ("carbs", d.carbs_g),
              ("fat", d.fat_g)) if v is not None]  # fmt: skip
    if macros:
        lines.append(", ".join(macros).capitalize())
    if d.note:
        lines.append(f"⚠ {d.note}")
    lines.append("An estimate by the frontier model: pick a smaller or bigger portion if it is "
                 "off, or say “I ate 500 kcal for lunch” instead.")  # fmt: skip
    return "\n".join(lines)


def saved_text(s: Saved) -> str:
    return f"✓ {s.message}"


def refusal_text(r: Refusal) -> str:
    # The web page says "use the pages above"; here there are no pages above.
    return (
        r.message.replace("You can also use the pages above.", "You can also use the app.")
        .replace("Use the pages above.", "Use the app.")
        .replace("on the pages", "in the app")
    )


def card_text(c: Card) -> str:
    lines = [c.question]
    if c.mail_draft:
        d = c.mail_draft
        lines += ["", f"To: {d.to or '(no address yet)'}", f"Subject: {d.subject or '(none)'}",
                  "", d.body]  # fmt: skip
        if not d.to:
            lines += ["", "Say it again with the address, like “draft an email to "
                      "name@example.com saying …”, or use the app."]  # fmt: skip
    lines += [f"⚠ {w}" for w in c.warnings]
    return "\n".join(lines)


def briefing_text(b: Briefing, person: str = "") -> str:
    """`person`: the chat's family member; only their own health line is in it."""
    lines = ["Good morning ☀️", ""]
    if b.parts:  # weather, plans, then reminders and dinner: already complete sentences
        lines += [p.text for p in b.parts]
    else:
        lines.append(b.summary)
        if b.agenda:
            lines += ["", "Today:"] + [f"• {a}" for a in b.agenda]
        if b.dinner:
            lines += ["", f"Dinner: {b.dinner.line}"]
    own = [h for h in b.health if person and h.casefold().startswith(f"{person.casefold()}:")]
    if own:
        lines += ["", "🩺 " + own[0].split(":", 1)[1].strip()]
    if b.news:
        lines += ["", "Headlines:"] + [f"• {n.title}" for n in b.news[:3]]
    return "\n".join(lines)


MAX_RECEIPT_LINES = 15


def receipt_text(d: Draft) -> str:
    """A receipt as read, for a chat message: the lines, the total, what to check."""
    how = {"frontier": "frontier model", "pdf-text": "PDF text", "ocr": "photo, read on the Pi"}[
        d.method
    ]
    head = f"🧾 {d.store or 'Receipt'}, {d.date.day} {d.date:%b %Y} · read from the {how}"
    lines = [head]
    for i in d.items[:MAX_RECEIPT_LINES]:
        qty = f" ×{i.qty.normalize():f}" if i.qty != 1 else ""
        lines.append(f"• {i.name}{qty}  {i.amount}  ({i.category})")
    if len(d.items) > MAX_RECEIPT_LINES:
        lines.append(f"…and {len(d.items) - MAX_RECEIPT_LINES} more")
    if not d.items:
        lines.append("I could not read any items.")
    lines.append(f"Total: {d.total} {d.currency}")
    lines += [f"⚠️ {w}" for w in d.warnings]
    lines.append("Nothing is saved yet. To change a line, use the app (Expenses → Add a receipt).")
    return "\n".join(lines)


def expense_line(x) -> str:
    note = f", {x.note}" if x.note else ""
    return f"{x.amount} {x.currency} {x.category}{note} ({x.date.day} {x.date:%b})"


def receipt_attached_text(done: Committed) -> str:
    r, expense = done.receipt, done.expenses[0]
    return f"✓ The receipt ({len(r.items)} items) is now on {expense_line(expense)}."


def receipt_saved_text(done: Committed) -> str:
    r = done.receipt
    parts = ", ".join(f"{e.amount} {e.category}" for e in done.expenses)
    return f"✓ Saved {r.store or 'the receipt'} ({len(r.items)} items): {parts}."
