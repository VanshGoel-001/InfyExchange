"""Admin-pinned listings for the Home page hero.

One nullable column. The previous revision's code never reads or writes it, so it keeps working while this one
rolls out; every existing listing starts unpinned (NULL).

Revision ID: p2a0e7b41d96
Revises: o1f9d6a30c85
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "p2a0e7b41d96"
down_revision: Union[str, Sequence[str], None] = "o1f9d6a30c85"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("listings") as batch_op:
        batch_op.add_column(sa.Column("hero_pinned_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("listings") as batch_op:
        batch_op.drop_column("hero_pinned_at")
