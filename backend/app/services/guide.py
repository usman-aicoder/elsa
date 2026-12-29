"""The guide: what Elsa can do, as a welcome ("hi Elsa", "what can you do?") and one short
page per topic ("expenses", "help with health"). Fixed words in code, no model: the examples are
sentences Elsa really understands, and the "try" questions only read (anything that saves
still comes back as a Yes / Cancel card).

`telegram`: the chat it is shown in. Some things only happen in one place (the health setup and
the food-photo calories are Telegram chats; the pages are on the web), so a line can differ.
"""

from dataclasses import dataclass, field

from pydantic import BaseModel


@dataclass(frozen=True)
class Topic:
    key: str
    icon: str
    name: str
    what: str
    say: list[str]
    tips: list[str] = field(default_factory=list)  # [both], or [web, telegram] when they differ
    tips_telegram: list[str] | None = None
    tries: list[tuple[str, str]] = field(default_factory=list)  # (button, question): reads only
    page: str = ""


TOPICS: list[Topic] = [
    Topic(
        "calendar",
        "📅",
        "Calendar",
        "Your events and plans, shared with Google Calendar when it is connected.",
        [
            "Dentist tomorrow at 9",
            "Dinner with Sara on Friday at 7pm",
            "What's on this week?",
            "Events in January",
            "Move the dentist to 10:30",
            "Delete the dentist event",
        ],
        [
            "A new or changed event comes back with Yes / Cancel first.",
            "The morning briefing tells you what is on today.",
        ],
        tries=[("What's on today?", "what's on today?"), ("This week", "what's on this week?")],
        page="/calendar",
    ),
    Topic(
        "reminders",
        "⏰",
        "Reminders",
        "Things to remember at a time, once or repeating. I message you when they are due.",
        [
            "Remind me tomorrow at 9 to call the plumber",
            "Remind me every Monday at 8 to put out the bins",
            "What reminders do I have next week?",
            "Delete the plumber reminder",
        ],
        [
            "Reminders arrive in Telegram when it is connected (Settings → Telegram).",
            "Tick them off on the Reminders page.",
        ],
        ["When one is due I send it here with a Done button."],
        tries=[("Reminders this week", "what reminders do I have this week?")],
        page="/reminders",
    ),
    Topic(
        "expenses",
        "💸",
        "Expenses",
        "What you spend, by category, with the receipt kept on its expense.",
        [
            "Spent 240 on groceries",
            "Paid 89 for a taxi yesterday",
            "How much did I spend this month?",
            "How much did I spend on groceries this week?",
            "Change the last expense to 300",
        ],
        [
            "On the Expenses page: Log expense (with a receipt if you like), the month by "
            "category, and your budget."
        ],
        [
            "Send a photo or PDF of a receipt: I read the items, then you save it as one expense, "
            "split it by category, or put it on an expense you already have.",
            "A new expense comes back with Yes / Cancel first.",
        ],
        tries=[
            ("This month", "how much did I spend this month?"),
            ("This week", "how much did I spend this week?"),
        ],
        page="/expenses",
    ),
    Topic(
        "health",
        "🩺",
        "Health",
        "Calories, weight, blood sugar, steps, activity and water for each family member, with "
        "goals, gentle reminders and a report card at night.",
        [
            "My weight is 82 kg",
            "Drank 2 glasses of water",
            "Walked 6000 steps",
            "I ate 400 kcal for lunch",
            "How am I doing?",
            "How many calories today?",
        ],
        [
            "Goals: open the Health page, pick a name, and use Goals on their report card.",
            "“Dinner: chicken soup and two breads”, or “calories for today's dinner” (the "
            "planned one): I estimate the calories (when food photos are on in Settings), you "
            "correct them, then Log.",
            "Reminders (meals, water every hour, a short break, a walk, the night report card) "
            "are set in Telegram: say “health setup reminders” to Elsa's bot there.",
            "First, in Settings → Telegram, choose who each Telegram chat is for.",
        ],
        [
            "Say “health setup”: a few questions for your details, goals and daily reminders. "
            "Nothing is saved until the last Save, and you can run it again to change things.",
            "Only reminders: “health setup reminders”. Only one goal: “health setup weight goal”.",
            "A reminder has Done buttons that log it, and 💤 snoozes them for 2 h, 8 h or a day.",
            "“Breakfast: fried egg, two brown slices, milk tea” or a food photo: I estimate the "
            "calories (when food photos are on in Settings), you check, then Save.",
        ],
        tries=[("How am I doing?", "how am I doing?")],
        page="/health",
    ),
    Topic(
        "food",
        "🍽",
        "Food",
        "The week's breakfast, lunch and dinner, planned from the dishes you eat, with "
        "calories.",
        ["Dinner tomorrow: biryani", "Change today's lunch to daal and rice", "What's for dinner?"],
        ["On the Food page: the week plan, your dishes, a new plan, and a daily calorie target."],
        tries=[("What's for dinner?", "what's for dinner today?")],
        page="/food",
    ),
    Topic(
        "groceries",
        "🛒",
        "Groceries",
        "The shopping list, plus what to buy this week from your receipts and the food plan.",
        [
            "Add milk and eggs to the shopping list",
            "Take milk off the list",
            "What should we buy?",
            "How many milk did we buy this month?",
            "Never suggest cola",
        ],
        ["On the Groceries page you can also search for cheaper offers."],
        ["/groceries shows the list any time."],
        tries=[("Show the list", "what should we buy?")],
        page="/groceries",
    ),
    Topic(
        "notes",
        "📝",
        "Notes",
        "Quick things to keep without a time: ideas, sizes, numbers.",
        ["Note: the wifi password is on the router", "Note that Mia's shoe size is 32"],
        [
            "With a time it becomes a reminder instead (“remind me …”).",
            "All notes are on the Notes page.",
        ],
        page="/notes",
    ),
    Topic(
        "circles",
        "👨‍👩‍👧",
        "Circles",
        "Family and friends: people, their circles and birthdays.",
        ["When is Mia's birthday?"],
        ["Add people and circles on the Circles page. Birthdays come up in the briefing."],
        page="/circles",
    ),
    Topic(
        "news",
        "📰",
        "News & weather",
        "Headlines from your sources, the weather, and the morning briefing.",
        ["What's the weather?", "Any news?", "Search the web for …"],
        ["Sources and the news ticker are in Settings. The briefing is on the home page."],
        ["/briefing sends today's briefing; it also comes every morning."],
        tries=[("Weather", "what's the weather?"), ("Headlines", "what's the news?")],
        page="/news",
    ),
    Topic(
        "email",
        "✉",
        "Email",
        "Your Gmail: what is unread, one email read out, and drafts saved to Gmail (never "
        "sent).",
        [
            "Any new mail?",
            "Read the email from Lina",
            "Draft an email to Lina saying I'll be late",
        ],
        ["Gmail is connected in Settings → Google."],
        ["Gmail must be allowed for this chat in Settings → Telegram."],
        page="",
    ),
    Topic(
        "travel",
        "🚌",
        "Travel",
        "Public transport routes in Stockholm with SL's live times.",
        ["Next bus to Odenplan", "How do I get to Kista?", "How do I get to the dentist?"],
        ["Routes start from your home address (Settings → Routes)."],
        [
            "Share your location first and routes start from there for the next hour. Pick a "
            "route for its steps and a reminder to leave."
        ],
        page="",
    ),
]
BY_KEY = {t.key: t for t in TOPICS}


class GuideTopic(BaseModel):
    key: str
    icon: str
    name: str
    what: str
    say: list[str] = []
    tips: list[str] = []
    tries: list[str] = []  # read-only questions, for buttons
    page: str = ""


class Guide(BaseModel):
    """The welcome (topic None: every topic, short) or one topic in full."""

    greeting: str
    topic: GuideTopic | None = None
    topics: list[GuideTopic]


def _short(t: Topic) -> GuideTopic:
    return GuideTopic(key=t.key, icon=t.icon, name=t.name, what=t.what, page=t.page)


def _full(t: Topic, telegram: bool) -> GuideTopic:
    tips = t.tips_telegram if telegram and t.tips_telegram is not None else t.tips
    return GuideTopic(key=t.key, icon=t.icon, name=t.name, what=t.what, say=t.say, tips=tips,
                      tries=[q for _, q in t.tries], page=t.page)  # fmt: skip


def welcome(name: str = "", telegram: bool = False) -> Guide:
    hi = f"Hi {name} 👋" if name else "Hi 👋"
    pick = "Tap a topic to see how." if telegram else "Pick a topic to see how."
    return Guide(
        greeting=f"{hi} I'm Elsa, here to help with your daily life. {pick}",
        topics=[_short(t) for t in TOPICS],
    )


def topic(key: str, telegram: bool = False) -> Guide:
    t = BY_KEY[key]
    return Guide(greeting=f"{t.icon} {t.name}", topic=_full(t, telegram),
                 topics=[_short(x) for x in TOPICS])  # fmt: skip


def try_label(key: str, n: int) -> str:
    return BY_KEY[key].tries[n][0]


def text(g: Guide) -> str:
    """As a chat message (Telegram): plain text, the buttons go under it."""
    if g.topic is None:
        lines = [g.greeting, ""]
        lines += [f"{t.icon} {t.name}: {t.what}" for t in g.topics]
        lines += ["", "Write to me in your own words, send a voice message, or a photo of a "
                  "receipt or your food. “help” brings this back; /examples shows many more "
                  "examples."]  # fmt: skip
        return "\n".join(lines)
    t = g.topic
    lines = [f"{t.icon} {t.name}", t.what, "", "Try saying:"]
    lines += [f"• “{s}”" for s in t.say]
    if t.tips:
        lines.append("")
        lines += [f"💡 {tip}" for tip in t.tips]
    return "\n".join(lines)
