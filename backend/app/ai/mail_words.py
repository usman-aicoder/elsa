"""Mail sentences read in code: open one email, or draft one.

  "read the email from Lina"            -> read, who=Lina
  "what did Skatteverket send me?"        -> read, who=Skatteverket
  "open my latest email about the school" -> read, about=the school
  "draft an email to Lina saying I'll be late"     -> draft, who=Lina, message=I'll be late
  "email sara@example.com about the meeting on Friday" -> draft, about=the meeting on Friday
  "reply to Lina saying thanks, see you then"      -> draft, reply=True

A draft is always a card first, and Yes only puts it in Gmail's Drafts: "send an email" is read
as a draft too, and Elsa never sends one. "any new emails?" stays the unread check
(app.ai.read_words).
"""

import re
from dataclasses import dataclass

_MAIL = r"(?:e-?mails?|mails?|messages?)"
_POLITE = r"^(?:(?:can|could|would|will) you\s+|please\s+|i want (?:you )?to\s+|i'd like to\s+)*"
_NEWEST = r"(?:(?:latest|last|newest|most recent|new|recent)\s+)?"
_WHO = r"(?P<who>[\w.+-]+@[\w.-]+\.\w+|[^\s,?.!:]+(?:\s+[^\s,?.!:]+){0,2}?)"
_ABOUT = r"(?:\s+(?:about|on|regarding|re)\s+(?P<about>.+?))?"

_READ = [
    # read/open/show (me) (my|the) (latest) email (from X) (about Y)
    re.compile(
        _POLITE
        + r"(?:read|open|show|get)(?:\s+me)?\s+(?:my\s+|the\s+|an?\s+)?"
        + _NEWEST
        + _MAIL
        + r"(?:\s+from\s+"
        + _WHO
        + r")?"
        + _ABOUT
        + r"\s*[?.!]*$",
        re.I,
    ),
    # read Lina's (latest) email
    re.compile(
        _POLITE
        + r"(?:read|open|show)(?:\s+me)?\s+(?P<who>[^\s,?.!]+(?:\s+[^\s,?.!]+)?)'s\s+"
        + _NEWEST
        + _MAIL
        + _ABOUT
        + r"\s*[?.!]*$",
        re.I,
    ),
    # what did X write / send / email (me) (about Y)
    re.compile(
        r"^what\s+(?:did|has)\s+" + _WHO + r"\s+(?:write|written|send|sent|e-?mail(?:ed)?|"
        r"mail(?:ed)?)(?:\s+(?:me|us))?" + _ABOUT + r"\s*[?.!]*$",
        re.I,
    ),
    # any email from X? / is there an email from X?
    re.compile(
        r"^(?:(?:is there|did i get|have i got|do i have)\s+)?(?:any|an?)\s+(?:new\s+)?"
        + _MAIL
        + r"\s+from\s+"
        + _WHO
        + _ABOUT
        + r"\s*[?.!]*$",
        re.I,
    ),
]

_SAY = (
    r"(?:(?:\s*:|\s*,?\s+(?:saying|that says|to say|telling (?:him|her|them)(?: that)?|"
    r"tell(?:ing)? (?:him|her|them)(?: that)?|asking (?:him|her|them)?(?: if| whether| to)?|"
    r"and (?:say|tell (?:him|her|them))(?: that)?|that|with)\s*:?)\s+(?P<message>.+))"
)
_DRAFT_ABOUT = r"(?:\s+(?:about|regarding|re)\s+(?P<about>.+?))"

_DRAFT = [
    # draft / write / send an email to X (saying ... | about ...)
    re.compile(
        _POLITE + r"(?:draft|write|compose|prepare|make|send|start)(?:\s+(?:me|up))?\s+"
        r"(?:an?\s+|the\s+)?(?:new\s+)?(?:e-?mail|mail|message)(?:\s+to\s+" + _WHO + r")?"
        r"(?:" + _SAY + r"|" + _DRAFT_ABOUT + r")?\s*[.!]*$",
        re.I,
    ),
    # email X saying ... / email X about ...
    re.compile(
        _POLITE + r"(?:e-?mail|mail)\s+" + _WHO + r"(?:" + _SAY + r"|" + _DRAFT_ABOUT + r")"
        r"\s*[.!]*$",
        re.I,
    ),
    # reply to (the email from) X saying ...
    re.compile(
        _POLITE
        + r"(?P<reply>reply|answer|respond)(?:\s+to)?\s+(?:the\s+"
        + _NEWEST
        + _MAIL
        + r"\s+from\s+)?"
        + _WHO
        + r"(?:'s\s+"
        + _NEWEST
        + _MAIL
        + r")?(?:"
        + _SAY
        + r"|"
        + _DRAFT_ABOUT
        + r")?\s*[.!]*$",
        re.I,
    ),
]

_NOT_A_NAME = {"me", "my", "the", "it", "this", "that", "them", "him", "her", "us"}


@dataclass
class MailIntent:
    op: str  # "read" | "draft"
    who: str = ""
    about: str = ""
    message: str = ""
    reply: bool = False


def _tidy(text: str | None) -> str:
    return (text or "").strip().strip(" ,.?!\"'“”")


def _person(text: str | None) -> str:
    """ "Lina's email" -> "Lina" """
    who = re.sub(r"'s(?:\s+" + _NEWEST + _MAIL + r")?$", "", _tidy(text), flags=re.I)
    return _tidy(who)


def _message(text: str | None) -> str:
    return (text or "").strip().strip('"“”').strip()


def parse(text: str) -> MailIntent | None:
    sentence = " ".join(text.replace("’", "'").split())
    for pattern in _DRAFT:
        if m := pattern.match(sentence):
            found = m.groupdict()
            who = _person(found.get("who"))
            if who.casefold() in _NOT_A_NAME:
                return None
            message = _message(found.get("message"))
            return MailIntent(op="draft", who=who, about=_tidy(found.get("about")),
                              message=message, reply=bool(found.get("reply")))  # fmt: skip
    for pattern in _READ:
        if m := pattern.match(sentence):
            found = m.groupdict()
            who = _person(found.get("who"))
            if who.casefold() in _NOT_A_NAME:
                who = ""
            return MailIntent(op="read", who=who, about=_tidy(found.get("about")))
    return None
