"""What counts as "typed something" in free text. Mirrored by src/utils/validate.js (cleanText, visibleLength).

Spaces and invisible format characters (Unicode category Cf: zero-width space, ZWJ/ZWNJ, word joiner, BOM,
direction marks, soft hyphen) do not count towards a required field or a minimum length, so a title made only of
U+200B is blank. ZWJ/ZWNJ inside a word are kept: Indic scripts need them.
"""

import unicodedata

# The same set as JavaScript's \s, so client and server agree character for character (Python's str.isspace()
# differs: it adds U+001C-U+001F and U+0085 and leaves out U+FEFF).
_SPACES = frozenset("\t\n\v\f\r       　﻿") | frozenset(map(chr, range(0x2000, 0x200B)))


def is_invisible(char: str) -> bool:
    return char in _SPACES or unicodedata.category(char) == "Cf"


def clean_text(value: str) -> str:
    """Strip spaces and invisible characters from both ends; what is inside stays as typed."""
    start, end = 0, len(value)
    while start < end and is_invisible(value[start]):
        start += 1
    while end > start and is_invisible(value[end - 1]):
        end -= 1
    return value[start:end]


def visible_length(value: str) -> int:
    """Length once the ends are cleaned, not counting format characters. Spaces between words still count, as
    the minimum-length rules always have ("a b" is 3)."""
    return sum(1 for char in clean_text(value) if unicodedata.category(char) != "Cf")
