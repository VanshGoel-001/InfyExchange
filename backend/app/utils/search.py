"""Search.

Every typed word has to match. Two ways of matching exist:

* **ranked** (PostgreSQL with the `pg_trgm` extension and the `listings.search_vector` column, both made
  by migration `l8c6a3d07f52`): full-text prefix matching plus trigram similarity, so partial words, plurals
  and small typos match, and results can be ordered by how well they match.
* **basic** (everything else, including the SQLite the tests run on, and PostgreSQL if that migration
  could not create the extension): case-insensitive "contains" on each field, newest first.

Which one is used is decided once per process by `search_mode`. Category words ("tt", "laptop") come from
the admin-edited keywords in the `categories` table in both.
"""

import logging
import re

from sqlalchemy import func, literal_column, or_, text
from sqlalchemy.orm import Session

from app.models.listing import Listing
from app.services import categories

logger = logging.getLogger(__name__)

MAX_WORDS = 8
MAX_WORD_LENGTH = 40

# How alike a typed word and a title or brand must be to count as a (possibly misspelt) match, 0 to 1. Measured on
# PostgreSQL: 0.5 keeps "yonx" (0.60), "laptp" (0.67) and "protien" (0.50) and drops "racket" vs "cricket" (0.43).
# Words shorter than MIN_SIMILAR_LENGTH only match by prefix or keyword: three letters are too alike to everything.
SIMILARITY_THRESHOLD = 0.5
MIN_SIMILAR_LENGTH = 4

SORTS = ("relevance", "newest", "price_asc", "price_desc")

_NOT_WORD = re.compile(r"[^a-z0-9]+")

# "ranked" or "basic", worked out on first use. None: not checked yet.
_mode: str | None = None


def escape_like(text_value: str) -> str:
    """Make %, _ and the backslash ordinary characters inside a LIKE pattern (used with escape="\\")."""
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def contains(column, text_value: str):
    return column.ilike(f"%{escape_like(text_value)}%", escape="\\")


def search_words(query: str | None) -> list[str]:
    return [word[:MAX_WORD_LENGTH] for word in (query or "").lower().split()][:MAX_WORDS]


def word_filters(columns: list, query: str | None) -> list:
    """Basic matching for any table: one condition per word (the caller ANDs them), each word in any of the columns."""
    return [or_(*(contains(column, word) for column in columns)) for word in search_words(query)]


def reset_search_mode() -> None:
    global _mode
    _mode = None


def search_mode(db: Session) -> str:
    """ "ranked" when this database can do it, else "basic". Checked once, then remembered."""
    global _mode

    if _mode is not None:
        return _mode

    mode = "basic"

    if db.get_bind().dialect.name == "postgresql":
        try:
            ready = db.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') "
                    "AND EXISTS (SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'listings' AND column_name = 'search_vector')"
                )
            )
            mode = "ranked" if ready else "basic"
        except Exception:
            db.rollback()
            logger.exception("Could not check for ranked search; using basic search.")

        if mode == "basic":
            logger.warning("Ranked search is not available on this database; using basic search.")

    _mode = mode
    return mode


def _stems(word: str) -> list[str]:
    """The word as letters and digits only, plus its singular: "rackets" also searches "racket"."""
    clean = _NOT_WORD.sub("", word)

    if not clean:
        return []

    stems = [clean]

    if len(clean) > 3 and clean.endswith("es"):
        stems.append(clean[:-2])
    if len(clean) > 3 and clean.endswith("s"):
        stems.append(clean[:-1])

    return stems


def _tsquery(stems: list[str]) -> str:
    return " | ".join(f"{stem}:*" for stem in stems)


def _basic_word(db: Session, word: str):
    fields = [
        contains(Listing.title, word),
        contains(Listing.description, word),
        contains(Listing.brand, word),
        contains(Listing.location, word),
    ]

    slugs = categories.slugs_for_word(db, word)

    if slugs:
        fields.append(Listing.category_slug.in_(slugs))

    return or_(*fields)


def listing_search_filters(db: Session, query: str | None) -> list:
    """Basic matching for listings: one condition per word; the caller ANDs them."""
    return [_basic_word(db, word) for word in search_words(query)]


def _ranked_word(db: Session, word: str):
    """A word matches by prefix in the weighted text, by likeness to the title or brand, or as it does in basic search."""
    conditions = [_basic_word(db, word)]
    stems = _stems(word)

    if stems:
        vector = literal_column("listings.search_vector")
        conditions.append(vector.op("@@")(func.to_tsquery("simple", _tsquery(stems))))

        if len(stems[0]) >= MIN_SIMILAR_LENGTH:
            conditions.append(func.word_similarity(stems[0], func.lower(Listing.title)) >= SIMILARITY_THRESHOLD)
            conditions.append(
                func.word_similarity(stems[0], func.lower(func.coalesce(Listing.brand, ""))) >= SIMILARITY_THRESHOLD
            )

    return or_(*conditions)


def _score(words: list[str]):
    """How well a listing matches: weighted text rank, likeness of title and brand, and a small boost for newer ones."""
    stems = [stem for word in words for stem in _stems(word)]
    phrase = " ".join(_NOT_WORD.sub("", word) for word in words).strip()

    score = (
        func.similarity(func.lower(Listing.title), phrase)
        + 0.5 * func.similarity(func.lower(func.coalesce(Listing.brand, "")), phrase)
        # Halves roughly every three weeks; only ever a tie-breaker between similar matches.
        + 0.1 * func.exp(-func.extract("epoch", func.now() - Listing.created_at) / 2_592_000.0)
    )

    if stems:
        score = score + func.ts_rank_cd(literal_column("listings.search_vector"), func.to_tsquery("simple", _tsquery(stems)))

    return score


def apply_listing_search(db: Session, statement, query: str | None, sort: str | None, mode: str):
    """Add the search conditions and the ordering to a listings query."""
    words = search_words(query)
    ranked = mode == "ranked" and bool(words)

    for word in words:
        statement = statement.where(_ranked_word(db, word) if ranked else _basic_word(db, word))

    sort = sort or ("relevance" if words else "newest")

    if sort == "price_asc":
        return statement.order_by(Listing.price.asc(), Listing.created_at.desc())
    if sort == "price_desc":
        return statement.order_by(Listing.price.desc(), Listing.created_at.desc())
    if sort == "relevance" and ranked:
        return statement.order_by(_score(words).desc(), Listing.created_at.desc())

    return statement.order_by(Listing.created_at.desc())
