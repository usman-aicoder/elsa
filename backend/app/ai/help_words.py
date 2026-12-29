"""A greeting or a question about Elsa herself, read in code: "hi Elsa", "what can you do?",
"help" -> the welcome; "expenses", "help with health", "how do I use the calendar?" -> that
topic's guide. Anything more ("hi, spent 200 on food") is not a help question: the greeting is
dropped later (app.ai.clean) and the rest is understood as usual."""

import re

# The words for each topic, as people say them ("expenses", "help with my spending").
NAMES = {
    "calendar": ["calendar", "calender", "events", "event", "agenda", "schedule", "plans",
                 "appointments"],
    "reminders": ["reminders", "reminder", "remind", "to do", "todo", "todos", "to dos"],
    "expenses": ["expenses", "expense", "spending", "money", "budget", "receipts", "receipt",
                 "costs"],
    "health": ["health", "wellness", "fitness", "goals", "health goals", "weight", "calories",
               "water", "steps", "health reminders", "report card"],
    "food": ["food", "meals", "meal plan", "food plan", "dinner plan", "recipes", "dishes"],
    "groceries": ["groceries", "grocery", "shopping", "offers"],
    "notes": ["notes", "note"],
    "circles": ["circles", "circle", "family", "friends", "people", "contacts", "birthdays"],
    "news": ["news", "weather", "briefing", "headlines", "search", "web search"],
    "email": ["email", "emails", "e-mail", "mail", "gmail", "inbox"],
    "travel": ["travel", "routes", "route", "transport", "bus", "sl", "directions", "trains"],
}  # fmt: skip
WORD = {w: key for key, words in NAMES.items() for w in words}
# Alone, these are more likely a question about the numbers ("water?"), so they need a help word.
NOT_ALONE = {"weight", "calories", "water", "steps", "search", "web search"}

_GREET = re.compile(
    r"^(?:hi+|hello|hell?o+|hey+|hej|hallo|hiya|howdy|yo|salaam|salam|"
    r"(?:as+)?-?salamu?\s*(?:o|u)?\s*alaikum|good\s+(?:morning|afternoon|evening|day))"
    r"(?:\s+(?:there|elsa|mitlda|matilida|mathilda|matlida|dear|again))*\b[\s,.!:;-]*"
)
_ELSA = re.compile(r"^(?:ok(?:ay)?\s+|so\s+)?(?:elsa|mitlda|mathilda)\b[\s,.!:;-]*")
_HELP = re.compile(
    r"^(?:help(?:\s+me)?|menu|guide|features|options|commands|start|"
    r"what\s+(?:else\s+)?can\s+(?:you|u)\s+(?:do|help(?:\s+me)?(?:\s+with)?)(?:\s+for\s+me)?|"
    r"what\s+do\s+you\s+do|how\s+are\s+(?:you|u)(?:\s+doing)?(?:\s+today)?|"
    r"how\s+(?:can|do)\s+you\s+help(?:\s+me)?|how\s+do(?:es)?\s+"
    r"(?:you|this|it)\s+work|what\s+are\s+you|who\s+are\s+you|"
    r"(?:show|tell)\s+me\s+what\s+you\s+can\s+do|what\s+can\s+i\s+(?:ask|say|do)(?:\s+you)?|"
    r"how\s+(?:do|can)\s+i\s+use\s+(?:you|this|elsa)|"
    r"what\s+(?:are\s+)?(?:your|the)\s+(?:features|options|topics|categories))$"
)
_TOPIC = [
    re.compile(r"^(?:help|guide|info|tips)\s+(?:with\s+|for\s+|on\s+|about\s+)?(?P<t>.+)$"),
    re.compile(r"^(?P<t>.+?)\s+(?:help|guide|info|tips|page|section|category|feature|features)$"),
    re.compile(r"^how\s+(?:do|can|should)\s+i\s+(?:use|do|set\s?up|start\s+with)\s+(?P<t>.+)$"),
    re.compile(r"^how\s+(?:does|do)\s+(?P<t>.+?)\s+work$"),
    re.compile(r"^(?:tell\s+me|teach\s+me|explain)\s+(?:about\s+)?(?P<t>.+)$"),
    re.compile(r"^what\s+about\s+(?P<t>.+)$"),
    re.compile(r"^what\s+can\s+(?:you|u|i)\s+do\s+(?:with|for|about|in)\s+(?P<t>.+)$"),
    re.compile(r"^how\s+(?:can|do)\s+you\s+help\s+(?:me\s+)?(?:with\s+)?(?P<t>.+)$"),
]


def _tidy(text: str) -> str:
    s = " ".join(text.replace("’", "'").casefold().split())
    s = re.sub(r"^(?:please|pls|can you|could you)\s+", "", s)
    return re.sub(r"\s+(?:please|pls)$", "", s.strip(" .!?,")).strip(" .!?,")


def _topic(words: str, alone: bool) -> str | None:
    words = re.sub(r"^(?:the|my|your|a|our)\s+", "", words.strip(" .!?,"))
    words = re.sub(r"\s+(?:category|page|section|part|feature|features)$", "", words)
    if alone and words in NOT_ALONE:
        return None
    return WORD.get(words)


def parse(text: str) -> str | None:
    """ "" for the welcome, a topic key ("expenses") for one guide, None when it is neither."""
    s = _tidy(text)
    if s.startswith("/"):
        return None
    greeted = _GREET.match(s)
    rest = s[greeted.end() :] if greeted else s
    rest = _ELSA.sub("", rest).strip(" .!?,")
    if not rest:
        return "" if greeted or s else None
    if _HELP.match(rest):
        return ""
    if (key := _topic(rest, alone=True)) is not None:
        return key
    for pattern in _TOPIC:
        if (m := pattern.match(rest)) and (key := _topic(m.group("t"), alone=False)):
            return key
    return None
