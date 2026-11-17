"""ranked search: pg_trgm, a weighted search column and its indexes (PostgreSQL only)

Backward compatible with the previous revision's code: it only adds an extension, a generated column
the application never writes, and two indexes.

It is deliberately tolerant. A failed migration stops the service from starting, and whether the
database role may create the extension depends on the hosting plan. So the whole step runs inside a
savepoint: if PostgreSQL refuses, the savepoint is rolled back, a warning is logged, and the application
keeps using basic search (see app/utils/search.py `search_mode`). On SQLite it does nothing.

Revision ID: l8c6a3d07f52
Revises: k7b5f2c96e41
Create Date: 2026-11-17 13:00:00

"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'l8c6a3d07f52'
down_revision: Union[str, Sequence[str], None] = 'k7b5f2c96e41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

# "simple": words are kept as typed (no English stemming), which suits brand and product names.
# Title and brand weigh most (A), then the place (C), then the description (D).
SEARCH_VECTOR = (
    "setweight(to_tsvector('simple', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('simple', coalesce(brand, '')), 'A') || "
    "setweight(to_tsvector('simple', coalesce(location, '')), 'C') || "
    "setweight(to_tsvector('simple', coalesce(description, '')), 'D')"
)

STATEMENTS = (
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    f"ALTER TABLE listings ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS ({SEARCH_VECTOR}) STORED",
    "CREATE INDEX IF NOT EXISTS ix_listings_search_vector ON listings USING gin (search_vector)",
    "CREATE INDEX IF NOT EXISTS ix_listings_title_trgm ON listings USING gin (lower(title) gin_trgm_ops)",
)


def upgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name != 'postgresql':
        return

    try:
        with bind.begin_nested():
            for statement in STATEMENTS:
                bind.execute(sa.text(statement))
    except Exception as exc:  # noqa: BLE001 - any refusal must leave the service able to start
        logger.warning("Ranked search could not be set up (%s); basic search stays in use.", type(exc).__name__)


def downgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name != 'postgresql':
        return

    bind.execute(sa.text("DROP INDEX IF EXISTS ix_listings_title_trgm"))
    bind.execute(sa.text("DROP INDEX IF EXISTS ix_listings_search_vector"))
    bind.execute(sa.text("ALTER TABLE listings DROP COLUMN IF EXISTS search_vector"))
    # The extension is left in place: other objects may use it and dropping it gains nothing.
