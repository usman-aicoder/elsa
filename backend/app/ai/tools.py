"""The 9 Needle tools (PROJECT.md §10), declared as plain JSON schemas.

They are schemas only - no Python functions - so Needle has nothing it could execute.
It proposes a call; app.ai.decision decides; app.services.commands acts.
Dates and times stay the user's own words ("tomorrow at 9"); app.ai.when resolves them.
"""

WRITE_TOOLS = {"add_event", "add_reminder", "log_expense", "add_note"}
READ_TOOLS = {"list_events", "expense_summary", "get_briefing", "ask_assistant", "web_search"}
# Read in code (app.ai.read_words), never offered to Needle, so they are not in its 9 tools.
CODE_READ_TOOLS = {
    "check_mail",
    "read_mail",
    "find_route",
    "health_stats",
    "list_grocery",
    "product_stats",
    "guide",
    "estimate_meal",
}
ANY_READ = READ_TOOLS | CODE_READ_TOOLS
# Sends text outside the home network, so it always shows the exact query on a card first.
ALWAYS_CARD = {"add_event", "add_reminder", "log_expense", "web_search"}
# What each tool cannot do without (Elsa's names): a rescued call must have all of these.
REQUIRED = {
    "add_event": ("title", "when"),
    "add_reminder": ("text", "when"),
    "log_expense": ("amount", "category"),
    "add_note": ("text",),
    "list_events": ("range",),
    "expense_summary": ("period",),
    "get_briefing": ("part",),
    "ask_assistant": ("question",),
    "web_search": ("query",),
}  # check_mail takes nothing

SYSTEM = (
    "You are the command router of a personal assistant. Copy titles, messages, notes and "
    "date or time phrases verbatim from the user; never rephrase or resolve them. Map each "
    "explicit supported request to exactly one declared call. Do not guess missing values. "
    "Requests to delete, cancel, change or edit anything are not supported and return no "
    "call. Unsupported, invalid, ambiguous and negated requests return no call."
)


def _phrase(description: str, max_length: int = 60) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": max_length, "description": description}


def build_tools(categories: list[str]) -> list[dict]:
    category_hint = ", ".join(categories) if categories else "groceries, transport, other"
    return [
        {
            "name": "add_event",
            "description": "Add an event to the calendar: something happening at a date and "
            "time, like an appointment, meeting or dinner.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": _phrase("The event title copied word for word.", 100),
                    "when": _phrase("The date or time phrase copied word for word."),
                    "place": _phrase("The event location; include only when stated.", 100),
                },
                "required": ["title", "when"],
            },
        },
        {
            "name": "list_events",
            "description": "Show calendar events for a period.",
            "parameters": {
                "type": "object",
                "properties": {
                    "range": {
                        "type": "string",
                        "enum": ["today", "tomorrow", "this week", "next week"],
                        "description": "Which period to show.",
                    }
                },
                "required": ["range"],
            },
        },
        {
            "name": "add_reminder",
            "description": "Create a reminder that fires at a stated time. A reminder needs "
            "both a message and a time phrase.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": _phrase("What to be reminded about, copied word for word.", 200),
                    "when": _phrase(
                        "The date, time or repeat phrase copied word for word, e.g. "
                        "'tomorrow at 9' or 'every Monday at 7:30'."
                    ),
                },
                "required": ["text", "when"],
            },
        },
        {
            "name": "log_expense",
            "description": "Record money that was spent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": "The amount spent, as stated.",
                    },
                    "category": {
                        "type": "string",
                        "description": f"The spending category, one of: {category_hint}.",
                    },
                    "note": _phrase("The shop or what was bought; include only when stated."),
                },
                "required": ["amount", "category"],
            },
        },
        {
            "name": "expense_summary",
            "description": "Show how much money was spent in a period, optionally for one "
            "category.",
            "parameters": {
                "type": "object",
                "properties": {
                    "period": {
                        "type": "string",
                        "enum": ["today", "week", "month"],
                        "description": "Today, this week or this month.",
                    },
                    "category": {
                        "type": "string",
                        "description": "One spending category; include only when stated.",
                    },
                },
                "required": ["period"],
            },
        },
        {
            "name": "add_note",
            "description": "Save a note: a fact or piece of information to remember. Notes "
            "never fire alerts.",
            "parameters": {
                "type": "object",
                "properties": {"text": _phrase("The note content copied word for word.", 500)},
                "required": ["text"],
            },
        },
        {
            "name": "get_briefing",
            "description": "Tell the user about today's weather, the news or what to cook for "
            "dinner.",
            "parameters": {
                "type": "object",
                "properties": {
                    "part": {
                        "type": "string",
                        "enum": ["weather", "news", "dinner", "all"],
                        "description": "Which part of the morning briefing.",
                    }
                },
                "required": ["part"],
            },
        },
        _ASK_ASSISTANT,
        _WEB_SEARCH,
    ]


_ASK_ASSISTANT = {
    "name": "ask_assistant",
    "description": "Answer a question about the user's own calendar, reminders, "
    "spending or notes that the other tools cannot answer directly.",
    "parameters": {
        "type": "object",
        "properties": {"question": _phrase("The question copied word for word.", 300)},
        "required": ["question"],
    },
}


_WEB_SEARCH = {
    "name": "web_search",
    "description": "Search the internet for current information that is not in the user's own "
    "calendar, reminders, spending or notes, like opening hours, prices, facts or recent events.",
    "parameters": {
        "type": "object",
        "properties": {"query": _phrase("The search query copied word for word.", 200)},
        "required": ["query"],
    },
}


# --- Needle-style schemas ---------------------------------------------------------------------
# The same 4 write tools named and worded the way Needle's own example environments
# (needle/environments/productivity.py, data_capture.py) declare them, with the category as an
# enum. scripts/probe_needle.py compares both styles on the Pi; to_elsa() maps the answer
# back so decide() and Commands never see the difference.

NEEDLE_SYSTEM = (
    "Copy titles, messages, and date or time phrases verbatim from the user; never rephrase "
    "or resolve them. Map each explicit supported request to exactly one declared call. Do not "
    "guess missing values. Unsupported, invalid, ambiguous, and negated requests return no call."
)

# Needle-style name -> (Elsa tool, {Needle argument: Elsa argument})
_RENAMES = {
    "create_calendar_event": ("add_event", {"start_time_human": "when", "location": "place"}),
    "create_reminder": ("add_reminder", {"message": "text", "date_time_human": "when"}),
    "log_expense": ("log_expense", {"merchant": "note"}),
    "create_note": ("add_note", {}),
}


def build_needle_style_tools(categories: list[str]) -> list[dict]:
    reads = [t for t in build_tools(categories) if t["name"] in READ_TOOLS]
    return [
        {
            "name": "create_calendar_event",
            "description": "Create a calendar event with a title and start time. Copy both "
            "word for word; never rephrase or resolve them.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": _phrase("The event title copied word for word.", 120),
                    "start_time_human": _phrase(
                        "The start date or time phrase copied word for word."
                    ),
                    "location": _phrase("The event location; include only when stated.", 80),
                },
                "required": ["title", "start_time_human"],
            },
        },
        {
            "name": "create_reminder",
            "description": "Create a reminder that fires at a stated time. A reminder needs "
            "both a message and a time phrase.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": _phrase("What to be reminded about, copied word for word.", 120),
                    "date_time_human": _phrase(
                        "The user's date, time or repeat phrase copied word for word."
                    ),
                },
                "required": ["message", "date_time_human"],
            },
        },
        {
            "name": "log_expense",
            "description": "Record money spent. Log only amounts the user stated; never "
            "estimate.",
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 100000,
                        "description": "The amount as stated, digits only.",
                    },
                    "category": {
                        "type": "string",
                        "enum": categories or ["groceries", "transport", "other"],
                        "description": "The spending category that fits what was bought.",
                    },
                    "merchant": _phrase(
                        "The store or vendor copied word for word; include only when named."
                    ),
                },
                "required": ["amount", "category"],
            },
        },
        {
            "name": "create_note",
            "description": "Save a free-form note. Notes store information; they never fire "
            "alerts.",
            "parameters": {
                "type": "object",
                "properties": {"text": _phrase("The note content copied word for word.", 200)},
                "required": ["text"],
            },
        },
        *reads,
    ]


def to_elsa(response: dict) -> dict:
    """A Needle-style response with Elsa's tool and argument names (others pass through)."""

    def convert(calls: list[dict]) -> list[dict]:
        out = []
        for call in calls:
            name, renames = _RENAMES.get(call.get("name"), (call.get("name"), {}))
            args = {renames.get(k, k): v for k, v in (call.get("arguments") or {}).items()}
            out.append({**call, "name": name, "arguments": args})
        return out

    calls = convert(response.get("function_calls") or [])
    suppressed = convert(response.get("suppressed_calls") or [])

    validation = dict(response.get("validation") or {})
    paths = []
    for path in validation.get("ungrounded") or []:
        tool, dot, arg = str(path).partition(".")
        name, renames = _RENAMES.get(tool, (tool, {}))
        paths.append(f"{name}{dot}{renames.get(arg, arg)}")
    if "ungrounded" in validation:
        validation["ungrounded"] = paths
    raw = response.get("needle_calls", response.get("function_calls") or [])
    return {
        **response,
        "function_calls": calls,
        "suppressed_calls": suppressed,
        "validation": validation,
        "needle_calls": raw,
    }
