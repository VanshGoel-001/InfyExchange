"""Listing search: every word must match somewhere (title, description, brand, location or category).

Matching is case-insensitive and on parts of words. A small synonym map lets everyday words find the
right category ("tt" finds table tennis). Wildcard characters typed by a person are matched literally.
"""

from sqlalchemy import or_

from app.models.listing import Listing
from app.utils.enums import ListingCategory

MAX_WORDS = 8
MAX_WORD_LENGTH = 40

_C = ListingCategory

# What people type -> the categories they mean. Keep in step with ListingCategory.
CATEGORY_WORDS: dict[str, tuple[ListingCategory, ...]] = {
    "badminton": (_C.BADMINTON,),
    "shuttle": (_C.BADMINTON,),
    "shuttlecock": (_C.BADMINTON,),
    "racket": (_C.BADMINTON, _C.TENNIS, _C.SQUASH),
    "racquet": (_C.BADMINTON, _C.TENNIS, _C.SQUASH),
    "tt": (_C.TABLE_TENNIS,),
    "ping": (_C.TABLE_TENNIS,),
    "pong": (_C.TABLE_TENNIS,),
    "pingpong": (_C.TABLE_TENNIS,),
    "paddle": (_C.TABLE_TENNIS,),
    "table": (_C.TABLE_TENNIS,),
    "pool": (_C.POOL_SNOOKER,),
    "snooker": (_C.POOL_SNOOKER,),
    "billiards": (_C.POOL_SNOOKER,),
    "cue": (_C.POOL_SNOOKER,),
    "squash": (_C.SQUASH,),
    "tennis": (_C.TENNIS, _C.TABLE_TENNIS),
    "cricket": (_C.CRICKET,),
    "bat": (_C.CRICKET,),
    "wicket": (_C.CRICKET,),
    "stumps": (_C.CRICKET,),
    "football": (_C.FOOTBALL,),
    "soccer": (_C.FOOTBALL,),
    "studs": (_C.FOOTBALL,),
    "basketball": (_C.BASKETBALL,),
    "hoop": (_C.BASKETBALL,),
}


def escape_like(text: str) -> str:
    """Make %, _ and the backslash ordinary characters inside a LIKE pattern (used with escape="\\")."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def contains(column, text: str):
    return column.ilike(f"%{escape_like(text)}%", escape="\\")


def search_words(query: str | None) -> list[str]:
    return [word[:MAX_WORD_LENGTH] for word in (query or "").lower().split()][:MAX_WORDS]


def listing_search_filters(query: str | None) -> list:
    """One condition per word; the caller ANDs them, so every word has to match."""
    filters = []

    for word in search_words(query):
        fields = [
            contains(Listing.title, word),
            contains(Listing.description, word),
            contains(Listing.brand, word),
            contains(Listing.location, word),
        ]

        categories = CATEGORY_WORDS.get(word)

        if categories:
            fields.append(Listing.category.in_(categories))

        filters.append(or_(*fields))

    return filters
