"""Categories: a cached, read-only picture of the `categories` table, and the rules built on it.

Every listing page and every search needs the category tree, so it is read from the database at most
once a minute per process and after any admin change in this process. Other instances catch up within
that minute.
"""

import time
from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.listing import Listing
from app.utils.category_seed import LEGACY_TO_SLUG, SLUG_TO_LEGACY, seed_rows, slugify
from app.utils.enums import ListingCategory, ListingStatus

SNAPSHOT_SECONDS = 60
COUNT_SECONDS = 60

UNKNOWN = "category: Choose a category from the list"


@dataclass(frozen=True)
class Cat:
    id: int
    slug: str
    label: str
    icon: str
    parent_id: int | None
    applies_to: str
    keywords: tuple[str, ...]
    sort_order: int
    is_active: bool


@dataclass
class Snapshot:
    by_slug: dict[str, Cat] = field(default_factory=dict)
    by_id: dict[int, Cat] = field(default_factory=dict)
    mains: list[Cat] = field(default_factory=list)
    children: dict[int, list[Cat]] = field(default_factory=dict)
    loaded_at: float = 0.0


_snapshot: Snapshot | None = None
_counts: tuple[float, dict[str, int]] | None = None


def invalidate() -> None:
    """Forget the cached tree and counts (after an admin change, and between tests)."""
    global _snapshot, _counts
    _snapshot = None
    _counts = None


def invalidate_counts() -> None:
    """Forget the listing counts (a listing was posted, removed or moved), so the next page shows true shelves."""
    global _counts
    _counts = None


def _words(text: str | None) -> tuple[str, ...]:
    return tuple(part.strip().lower() for part in (text or "").split(",") if part.strip())


def snapshot(db: Session) -> Snapshot:
    global _snapshot

    if _snapshot is not None and time.monotonic() - _snapshot.loaded_at < SNAPSHOT_SECONDS:
        return _snapshot

    snap = Snapshot(loaded_at=time.monotonic())

    for row in db.scalars(select(Category).order_by(Category.sort_order, Category.id)):
        cat = Cat(
            id=row.id,
            slug=row.slug,
            label=row.label,
            icon=row.icon,
            parent_id=row.parent_id,
            applies_to=row.applies_to,
            keywords=_words(row.keywords),
            sort_order=row.sort_order,
            is_active=row.is_active,
        )
        snap.by_slug[cat.slug] = cat
        snap.by_id[cat.id] = cat

        if cat.parent_id is None:
            snap.mains.append(cat)
        else:
            snap.children.setdefault(cat.parent_id, []).append(cat)

    _snapshot = snap
    return snap


def is_leaf(cat: Cat) -> bool:
    """Listings and needs belong to a subcategory: a category that sits under a main one."""
    return cat.parent_id is not None


def find(db: Session, value: str | None) -> Cat | None:
    """A category by its slug, or by one of the old fixed codes (older clients and old links still send them)."""
    if not value:
        return None

    snap = snapshot(db)
    return snap.by_slug.get(value) or snap.by_slug.get(LEGACY_TO_SLUG.get(value, ""))


def resolve_for_post(db: Session, value: str | None, kind: str) -> Cat:
    """The subcategory a new listing ("LISTING") or need ("NEED") may be posted in, or a 422."""
    snap = snapshot(db)
    cat = find(db, value)

    if cat is None or not is_leaf(cat) or not cat.is_active or cat.applies_to not in ("BOTH", kind):
        raise HTTPException(status_code=422, detail=UNKNOWN)

    parent = snap.by_id.get(cat.parent_id)

    if parent is None or not parent.is_active:
        raise HTTPException(status_code=422, detail=UNKNOWN)

    return cat


def filter_slugs(db: Session, value: str) -> list[str]:
    """What `?category=` matches: a subcategory itself, or every subcategory of a main one. Hidden ones still filter."""
    cat = find(db, value)

    if cat is None:
        raise HTTPException(status_code=422, detail="category: Unknown category")

    if is_leaf(cat):
        return [cat.slug]

    return [child.slug for child in snapshot(db).children.get(cat.id, [])]


def legacy_codes_for(slugs: list[str]) -> list[ListingCategory]:
    """The old enum values whose rows belong to these subcategories (for rows the previous release wrote without a slug)."""
    wanted = set(slugs)
    return [ListingCategory(code) for code, slug in LEGACY_TO_SLUG.items() if slug in wanted]


def legacy_enum(slug: str) -> ListingCategory:
    """What goes in the old enum column, which the previous release still reads during a rollout."""
    return ListingCategory(SLUG_TO_LEGACY.get(slug, "OTHER"))


def slug_of(item) -> str:
    """The category of a listing or need as a slug, also for rows written before slugs existed."""
    return item.category_slug or LEGACY_TO_SLUG.get(getattr(item.category, "value", item.category), "other-items")


def slugs_for_word(db: Session, word: str) -> list[str]:
    """Subcategories a search word points at, through their keywords, their label or their main category's label."""
    snap = snapshot(db)
    found: list[str] = []

    for main in snap.mains:
        main_hit = word in main.label.lower().replace("&", " ").split()

        for child in snap.children.get(main.id, []):
            label_words = child.label.lower().replace("&", " ").replace("-", " ").split()

            if (
                main_hit
                or word in child.keywords
                or word in label_words
                # "racket" finds "rackets", "laptop" finds "laptops".
                or f"{word}s" in label_words
            ):
                found.append(child.slug)

    return found


def listing_counts(db: Session) -> dict[str, int]:
    """Active listings per subcategory, refreshed every few minutes: for "popular" and for hiding empty shelves."""
    global _counts

    if _counts is not None and time.monotonic() - _counts[0] < COUNT_SECONDS:
        return _counts[1]

    rows = db.execute(
        select(Listing.category_slug, func.count(Listing.id))
        .where(Listing.status == ListingStatus.ACTIVE, Listing.category_slug.is_not(None))
        .group_by(Listing.category_slug)
    ).all()

    counts = {slug: count for slug, count in rows}
    _counts = (time.monotonic(), counts)
    return counts


def unique_slug(db: Session, label: str) -> str:
    base = slugify(label) or "category"
    slug, n = base, 2

    while db.scalar(select(Category.id).where(Category.slug == slug)) is not None:
        suffix = f"-{n}"
        slug = base[: 40 - len(suffix)] + suffix
        n += 1

    return slug


def seed(db: Session) -> None:
    """Fill an empty `categories` table with the starting list (used by the tests; the migration does the same)."""
    ids: dict[str, int] = {}

    for row in seed_rows():
        category = Category(
            slug=row["slug"],
            label=row["label"],
            icon=row["icon"],
            parent_id=ids.get(row["parent"]) if row["parent"] else None,
            applies_to=row["applies_to"],
            keywords=row["keywords"],
            sort_order=row["sort_order"],
            is_active=True,
        )
        db.add(category)
        db.flush()
        ids[row["slug"]] = category.id

    db.commit()
    invalidate()
