"""categories: an editable two-level list instead of a fixed set

Backward compatible with the previous revision's code. It adds the `categories` table (seeded), and a
nullable `category_slug` on listings and needs, filled from the old enum column. The enum columns stay
and are still written, so the previous release keeps working during a rollout. They are dropped in a
later release, not here.

Revision ID: k7b5f2c96e41
Revises: j6a4e1b85d39
Create Date: 2026-11-17 12:00:00

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# Pure data, shared with the tests so both start from the same list.
from app.utils.category_seed import LEGACY_TO_SLUG, seed_rows


revision: str = 'k7b5f2c96e41'
down_revision: Union[str, Sequence[str], None] = 'j6a4e1b85d39'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    categories = op.create_table(
        'categories',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=40), nullable=False),
        sa.Column('label', sa.String(length=60), nullable=False),
        sa.Column('icon', sa.String(length=30), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('applies_to', sa.String(length=10), nullable=False, server_default=sa.text("'BOTH'")),
        sa.Column('keywords', sa.Text(), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['parent_id'], ['categories.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_categories_slug'), 'categories', ['slug'], unique=True)
    op.create_index(op.f('ix_categories_parent_id'), 'categories', ['parent_id'], unique=False)

    bind = op.get_bind()
    now = datetime.utcnow()
    ids: dict[str, int] = {}

    # One row at a time: a subcategory needs the id its main category was just given.
    for row in seed_rows():
        result = bind.execute(
            sa.insert(categories).values(
                slug=row['slug'],
                label=row['label'],
                icon=row['icon'],
                parent_id=ids.get(row['parent']) if row['parent'] else None,
                applies_to=row['applies_to'],
                keywords=row['keywords'],
                sort_order=row['sort_order'],
                is_active=True,
                created_at=now,
            )
        )
        ids[row['slug']] = result.inserted_primary_key[0]

    for table in ('listings', 'needs'):
        # batch mode: plain ALTER on PostgreSQL, table rebuild on SQLite.
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column('category_slug', sa.String(length=40), nullable=True))
            batch_op.create_index(batch_op.f(f'ix_{table}_category_slug'), ['category_slug'], unique=False)
            batch_op.create_foreign_key(f'fk_{table}_category_slug', 'categories', ['category_slug'], ['slug'])

        for code, slug in LEGACY_TO_SLUG.items():
            # The cast lets one statement compare the enum column with text on PostgreSQL and SQLite alike.
            bind.execute(
                sa.text(f"UPDATE {table} SET category_slug = :slug WHERE CAST(category AS VARCHAR(30)) = :code"),  # nosec B608 - table is one of two fixed names
                {"slug": slug, "code": code},
            )


def downgrade() -> None:
    for table in ('needs', 'listings'):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_constraint(f'fk_{table}_category_slug', type_='foreignkey')
            batch_op.drop_index(batch_op.f(f'ix_{table}_category_slug'))
            batch_op.drop_column('category_slug')

    op.drop_index(op.f('ix_categories_parent_id'), table_name='categories')
    op.drop_index(op.f('ix_categories_slug'), table_name='categories')
    op.drop_table('categories')
