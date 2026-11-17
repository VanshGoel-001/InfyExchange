"""accounts: inline phone with history, email codes, password change, last seen, digest, avatars; listing brand

Backward compatible with the previous revision's code: every new column is nullable or has a database
default, and the two new tables are unknown to the old code. Existing members are marked as having a
confirmed email (they were using the site before confirmation existed); only new sign-ups confirm.

Revision ID: j6a4e1b85d39
Revises: i5f3d0a74c28
Create Date: 2026-11-17 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'j6a4e1b85d39'
down_revision: Union[str, Sequence[str], None] = 'i5f3d0a74c28'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # batch mode: plain ALTER on PostgreSQL, table rebuild on SQLite.
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('phone_edit_count', sa.Integer(), nullable=False, server_default=sa.text('0')))
        batch_op.add_column(sa.Column('phone_updated_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('email_verified_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('pwd_changed_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('last_seen_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('digest_opt_in', sa.Boolean(), nullable=False, server_default=sa.text('true')))
        batch_op.add_column(sa.Column('last_digest_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('avatar_url', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('avatar_public_id', sa.String(length=255), nullable=True))

    op.execute("UPDATE users SET email_verified_at = created_at")

    with op.batch_alter_table('listings') as batch_op:
        batch_op.add_column(sa.Column('brand', sa.String(length=60), nullable=True))

    op.create_table(
        'phone_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('old_phone', sa.String(length=20), nullable=True),
        sa.Column('new_phone', sa.String(length=20), nullable=False),
        sa.Column('changed_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_phone_history_user_id'), 'phone_history', ['user_id'], unique=False)

    op.create_table(
        'email_codes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('purpose', sa.String(length=20), nullable=False),
        sa.Column('code_hash', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'purpose', name='uq_email_code_user_purpose'),
    )
    op.create_index(op.f('ix_email_codes_user_id'), 'email_codes', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_table('email_codes')
    op.drop_table('phone_history')
    with op.batch_alter_table('listings') as batch_op:
        batch_op.drop_column('brand')
    with op.batch_alter_table('users') as batch_op:
        for column in (
            'avatar_public_id', 'avatar_url', 'last_digest_at', 'digest_opt_in', 'last_seen_at',
            'pwd_changed_at', 'email_verified_at', 'phone_updated_at', 'phone_edit_count',
        ):
            batch_op.drop_column(column)
