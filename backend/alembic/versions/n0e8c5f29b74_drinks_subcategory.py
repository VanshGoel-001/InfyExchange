"""Add the "Drinks" subcategory under Food & supplements.

Data only, no schema change, so the previous revision's code runs unchanged. A database built from scratch
already has the row (the categories migration reads the same seed list), so this inserts it only when missing.

Revision ID: n0e8c5f29b74
Revises: m9d7b4e18a63
"""

from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "n0e8c5f29b74"
down_revision: Union[str, Sequence[str], None] = "m9d7b4e18a63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT id FROM categories WHERE slug = 'drinks'")).first():
        return

    parent = bind.execute(sa.text("SELECT id, icon FROM categories WHERE slug = 'food-supplements'")).first()
    if parent is None:  # an admin removed the main category: there is nowhere to put it
        return

    last = bind.execute(sa.text("SELECT COALESCE(MAX(sort_order), 0) FROM categories WHERE parent_id = :p"), {"p": parent.id}).scalar()
    bind.execute(
        sa.text(
            "INSERT INTO categories (slug, label, icon, parent_id, applies_to, keywords, sort_order, is_active, created_at) "
            "VALUES ('drinks', 'Drinks', :icon, :p, 'BOTH', :keywords, :sort_order, :active, :now)"
        ),
        {
            "icon": parent.icon,
            "p": parent.id,
            "keywords": "drink, juice, soda, cold coffee, milk, buttermilk, lemonade",
            "sort_order": last + 1,
            "active": True,
            "now": datetime.utcnow(),
        },
    )


def downgrade() -> None:
    # Left in place when something has been posted in it: removing it would break those rows.
    op.execute(
        "DELETE FROM categories WHERE slug = 'drinks' "
        "AND NOT EXISTS (SELECT 1 FROM listings WHERE category_slug = 'drinks') "
        "AND NOT EXISTS (SELECT 1 FROM needs WHERE category_slug = 'drinks')"
    )
