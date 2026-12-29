"""Tidy a typed or spoken sentence before Needle sees it.

People write "Ok add dinner tomorrow at 7PM" and "What is total expense today ?". The opening
filler and the stray space before the question mark only distract a 26 MB router, so they are
dropped. Only the start and the punctuation are touched: the words that matter (titles, times,
amounts) are never changed, and the original sentence is still what the log keeps.
"""

import re

_FILLER = re.compile(
    r"^(?:(?:ok(?:ay|ey)?|hey|hi|hello|yo|so|well|please|pls|and|also|then|elsa)\b"
    r"[\s,.:;!-]*)+",
    re.IGNORECASE,
)
_SPACE_BEFORE = re.compile(r"\s+([?!.,;:])")


def for_needle(text: str) -> str:
    sentence = " ".join(text.replace("’", "'").split())
    sentence = _SPACE_BEFORE.sub(r"\1", sentence)
    stripped = _FILLER.sub("", sentence).strip()
    return stripped or sentence
