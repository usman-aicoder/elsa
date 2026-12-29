"""Model-first routing: the tools the frontier model chooses from when it reads every sentence.

When the frontier model is switched on for sentences, it reads every free-typed sentence. The
code rules (food_words, change_words, health_words, ...) only read sentences in the shapes
they know, and the same request can be said in many ways. Here the model only proposes. Each
tool is the same intent a code rule produces (app.ai.change_words.ChangeIntent, grocery_words.
GroceryIntent, ...), and app.services.commands turns it into a decision with the code that checks
it, works out dates and totals, and shows a Yes/Cancel card for anything that saves.

Schemas only, as in app.ai.tools: the model has nothing it could run.
"""

from app.ai.tools import build_tools

# The model's names for what code reads (app.services.commands._from_model).
STRUCTURED = {
    "show_calendar",
    "change_item",
    "plan_meal",
    "meal_calories",
    "shopping_list",
    "purchases",
    "health",
    "check_mail",
    "read_mail",
    "draft_mail",
    "find_route",
}

ROUTER = (
    "You are the command router of Elsa, a personal assistant for daily life. The user's "
    "data (calendar, reminders, expenses, notes, family, health, food plan, shopping list, "
    "receipts, mail) is on their Raspberry Pi. Choose the call or calls that do what the user "
    "asks; the user may write casually, with typos, in any order. Copy titles, messages, notes, "
    "names, food and date or time phrases from the user's words; never resolve a date yourself "
    "and never invent values: leave out what was not said. Changing or deleting an event, "
    "reminder, expense or note is change_item; anything about a meal in the food plan is "
    "plan_meal ('dinner tomorrow black beans and rice'): a meal is never a calendar event, "
    "unless it is an occasion or with people ('Christmas dinner', 'dinner with Sara at 7'). "
    "Calories of something eaten, or of a planned meal, is meal_calories; health "
    "with action log is only for a number the user said. A question about the user's own data "
    "that no other call answers is ask_assistant, with the question copied. Use web_search "
    "only for public facts that cannot be in the user's data. Return no call for greetings, "
    'thanks, small talk, negated requests ("don\'t remind me") and anything Elsa cannot do.'
)


def _text(description: str, max_length: int = 60) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": max_length, "description": description}


def _enum(values: list[str], description: str) -> dict:
    return {"type": "string", "enum": values, "description": description}


_DAY = "The day as the user said it ('today', 'tomorrow', 'Friday', '5 Jan'); only when said."
_MEAL = ["breakfast", "lunch", "dinner"]

_CALENDAR = {
    "name": "show_calendar",
    "description": "Show what is in the calendar and the reminders for a day or period.",
    "parameters": {
        "type": "object",
        "properties": {
            "period": _text("The day or period as said: 'today', 'next week', 'in January', "
                            "'this weekend', 'from 10 to 16 feb', 'next 10 days'."),
            "what": _enum(["both", "events", "reminders"],
                          "Only events, only reminders, or both (the default)."),
        },
        "required": ["period"],
    },
}  # fmt: skip

_CHANGE = {
    "name": "change_item",
    "description": "Change or delete one event, reminder, expense or note that already exists "
    "(not a meal: that is plan_meal). Elsa finds the item and shows it on a card first.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": _enum(["change", "delete"], "Change it, or delete it."),
            "kind": _enum(["event", "reminder", "expense", "note"], "Only when the user says."),
            "item": _text("The words that name the item, as said: 'dentist', 'cab to "
                          "stockholm', 'milk'.", 100),
            "day": _text(_DAY),
            "latest": {"type": "boolean", "description": "The user means the last or latest one."},
            "new": _text("For a change: what it should become, as said ('10:30', 'Friday at "
                         "3', '300', 'call mum at 6').", 200),
            "receipt": {"type": "boolean",
                        "description": "Delete only the receipt of an expense, not the expense."},
        },
        "required": ["action"],
    },
}  # fmt: skip

_PLAN_MEAL = {
    "name": "plan_meal",
    "description": "Put a dish in the food plan, or change a planned breakfast, lunch or "
    "dinner ('change today's dinner to soup', 'pasta for lunch on Friday').",
    "parameters": {
        "type": "object",
        "properties": {
            "meal": _enum(_MEAL, "Which meal."),
            "day": _text(_DAY),
            "food": _text("The dish as said; leave out when the user did not say which.", 80),
        },
        "required": ["meal"],
    },
}  # fmt: skip

_MEAL_CALORIES = {
    "name": "meal_calories",
    "description": "Estimate the calories of a meal: something the user ate ('dinner: chicken "
    "soup and two breads'), or a meal in the food plan ('calories for today's dinner'). The "
    "user checks the estimate before it is logged.",
    "parameters": {
        "type": "object",
        "properties": {
            "food": _text("What was eaten, as said; leave out to use the planned meal.", 200),
            "meal": _enum([*_MEAL, "snack"], "Which meal, when said."),
            "day": _text("For a planned meal: the day as said; only when said."),
        },
    },
}  # fmt: skip

_SHOPPING = {
    "name": "shopping_list",
    "description": "The shopping (grocery) list: show it, add or remove items, never suggest "
    "an item, skip it for a while, or buy it regularly.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": _enum(["show", "add", "remove", "never", "skip", "always"],
                            "show the list; add; remove; never suggest again; skip for a while; "
                            "always = buy it regularly."),
            "items": {"type": "array", "items": _text("One item, as said.", 40), "maxItems": 10},
            "every": _enum(["week", "two weeks", "month"], "For always: how often."),
            "days": {"type": "integer", "minimum": 1, "maximum": 90,
                     "description": "For skip: for how many days, when said."},
        },
        "required": ["action"],
    },
}  # fmt: skip

_PURCHASES = {
    "name": "purchases",
    "description": "What was bought, counted from the receipts: how many of a product, how "
    "much was spent on one product or at one shop, when it was last bought, or what was bought.",
    "parameters": {
        "type": "object",
        "properties": {
            "question": _enum(["count", "spend", "last", "overview"],
                              "count = how many; spend = how much money on it; last = when "
                              "last bought; overview = what was bought."),
            "item": _text("The product, as said ('milk', 'meat').", 40),
            "shop": _text("The shop, when said ('ICA', 'Lidl').", 30),
            "period": _text("The period as said ('this month', 'in December'), when said."),
        },
        "required": ["question"],
    },
}  # fmt: skip

_HEALTH = {
    "name": "health",
    "description": "Health and goals: log a number the user said (weight, blood sugar, kcal, "
    "steps, minutes of activity, glasses of water), set a goal, or ask how someone is doing.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": _enum(["log", "goal", "ask"], "Log a number, set a goal, or ask."),
            "kind": _enum(["weight", "sugar", "calories", "steps", "activity", "water"],
                          "What it is about; leave out for 'how am I doing'."),
            "value": {"type": "number", "description": "The number said (a goal's low end)."},
            "high": {"type": "number", "description": "A goal range's high end, when said."},
            "by": _text("A goal's date as said ('March'), when said.", 40),
            "note": _text("A short note said with a number ('after a walk').", 60),
            "person": _text("A family member's name, when the user names someone else.", 40),
            "period": _enum(["today", "yesterday", "this week", "last week", "this month"],
                            "For ask."),
        },
        "required": ["action"],
    },
}  # fmt: skip

_CHECK_MAIL = {
    "name": "check_mail",
    "description": "Show the unread email.",
    "parameters": {"type": "object", "properties": {}},
}

_READ_MAIL = {
    "name": "read_mail",
    "description": "Open one email: the latest from someone, or about something.",
    "parameters": {
        "type": "object",
        "properties": {
            "sender": _text("Who it is from, as said.", 60),
            "about": _text("What it is about, as said.", 100),
        },
    },
}

_DRAFT_MAIL = {
    "name": "draft_mail",
    "description": "Write an email draft (saved in Gmail Drafts; the user sends it), or a "
    "reply to the latest email from someone.",
    "parameters": {
        "type": "object",
        "properties": {
            "to": _text("Who it is for, as said.", 60),
            "about": _text("What it is about, as said.", 100),
            "message": _text("What it should say, as said.", 500),
            "reply": {"type": "boolean", "description": "A reply to their latest email."},
        },
    },
}

_ROUTE = {
    "name": "find_route",
    "description": "Public transport in Stockholm (SL): how to get somewhere, the next bus.",
    "parameters": {
        "type": "object",
        "properties": {
            "to": _text("Where to, as said.", 80),
            "from": _text("Where from, when said (otherwise home or where the user is).", 80),
            "when": _text("The time as said ('at 9', 'tomorrow at 8'); leave out for now."),
            "arrive": {"type": "boolean",
                       "description": "The time is when to be there, not when to leave."},
            "mode": _enum(["bus", "metro", "train", "tram", "boat"], "Only when said."),
        },
        "required": ["to"],
    },
}  # fmt: skip


def build_all_tools(
    categories: list[str],
    *,
    mail: bool = False,
    routes: bool = False,
    health: bool = False,
    meals: bool = False,
    food: bool = False,
    grocery: bool = False,
    products: bool = False,
) -> list[dict]:
    """Every tool for the features this Elsa has. list_events is replaced by show_calendar
    (any period, worked out in code)."""
    tools = [t for t in build_tools(categories) if t["name"] != "list_events"]
    tools += [_CALENDAR, _CHANGE]
    if food:
        tools.append(_PLAN_MEAL)
    if health:
        tools.append(_HEALTH)
    if meals:
        tools.append(_MEAL_CALORIES)
    if grocery:
        tools.append(_SHOPPING)
    if products:
        tools.append(_PURCHASES)
    if mail:
        tools += [_CHECK_MAIL, _READ_MAIL, _DRAFT_MAIL]
    if routes:
        tools.append(_ROUTE)
    return tools
