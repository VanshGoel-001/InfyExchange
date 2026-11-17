from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import categories
from app.services.rate_limit import client_key, read_limiter


router = APIRouter(
    prefix="/api/categories",
    tags=["Categories"],
)


@router.get("")
def list_categories(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """The category tree people choose from: active main categories, each with its active subcategories.

    `listing_count` is the number of available listings, so the site can show only shelves that have
    something on them and suggest popular ones.
    """

    read_limiter.enforce(
        client_key(request, "read-categories"),
        "Too many requests. Please slow down.",
    )

    snap = categories.snapshot(db)
    counts = categories.listing_counts(db)

    tree = []

    for main in snap.mains:
        if not main.is_active:
            continue

        children = [
            {
                "slug": child.slug,
                "label": child.label,
                "icon": child.icon,
                "applies_to": child.applies_to,
                "keywords": list(child.keywords),
                "listing_count": counts.get(child.slug, 0),
            }
            for child in snap.children.get(main.id, [])
            if child.is_active
        ]

        tree.append(
            {
                "slug": main.slug,
                "label": main.label,
                "icon": main.icon,
                "listing_count": sum(child["listing_count"] for child in children),
                "children": children,
            }
        )

    # Changes rarely; a short browser cache saves a request on most page views.
    response.headers["Cache-Control"] = "public, max-age=120"

    return tree
