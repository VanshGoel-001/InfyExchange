import re
import unicodedata

# Letters (any script), combining marks, spaces and . ' ’ - . Nothing else: no digits, no < > / : @.
_PUNCTUATION = set(" .'’-")

# Something that reads as a web address: "http", "www", two or more letters, a dot and two or more letters
# ("evil.ru"), or a lone letter, a dot and a common domain ending ("x.com"). A lone initial before a dot is a name
# ("K.Ramesh", "S.R.Krishnan"); any other domain ending stays refused, as before.
_URL_LIKE = re.compile(
    r"(?i)\b(?:https?|ftp)\b|\bwww\b|[^\W\d_]{2,}\.[^\W\d_]{2,}"
    r"|(?<![^\W\d_])[^\W\d_]\.(?:com|net|org|in|io|co|me|app|dev|xyz|link|ly|info)\b"
)

_URL = re.compile(r"(?i)\b(?:https?://|ftp://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|in|io|co|me|app|dev|xyz|link|ly|info)\b\S*")


def _allowed(char: str) -> bool:
    return char.isalpha() or unicodedata.category(char).startswith("M") or char in _PUNCTUATION


# Zero-width non-joiner and joiner shape Indic conjuncts (Devanagari ksha with a ZWJ, Kannada "kannada" with a ZWNJ): allowed only between letters or marks.
_JOINERS = "\u200c\u200d"


def _allowed_at(text: str, index: int) -> bool:
    if text[index] not in _JOINERS:
        return _allowed(text[index])
    inside = 0 < index < len(text) - 1
    return inside and all(_allowed(c) and c not in _PUNCTUATION for c in (text[index - 1], text[index + 1]))


def is_valid_name(name: str) -> bool:
    """True when a person's name uses only letters, spaces and . ' - and does not look like a link."""
    text = name.strip()
    return bool(text) and all(_allowed_at(text, i) for i in range(len(text))) and not _URL_LIKE.search(text)


def clean_name(name: str | None, limit: int = 100) -> str:
    """Make a name that came from elsewhere (Google) safe to show: drop link-like words and disallowed characters."""
    words = [word for word in (name or "").split() if not _URL_LIKE.search(word)]
    text = "".join(char for char in " ".join(words) if _allowed(char))
    return " ".join(text.split())[:limit].strip()


def plain_preview(text: str | None, limit: int = 80) -> str:
    """A short plain-text preview of something a member typed: links become the word "link"."""
    flat = " ".join((text or "").split())
    flat = _URL.sub("link", flat)
    return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."
