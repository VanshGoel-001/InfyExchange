"""listing reports and offers against needs

Backward compatible with the previous revision's code: it only adds two tables the old code never touches.

Revision ID: m9d7b4e18a63
Revises: l8c6a3d07f52
Create Date: 2026-11-18 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'm9d7b4e18a63'
down_revision: Union[str, Sequence[str], None] = 'l8c6a3d07f52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'listing_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('listing_id', sa.Integer(), nullable=True),
        sa.Column('listing_title', sa.String(length=150), nullable=False),
        sa.Column('reporter_id', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False, server_default=sa.text("'OPEN'")),
        sa.Column('note', sa.String(length=300), nullable=True),
        sa.Column('resolved_by_id', sa.Integer(), nullable=True),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reporter_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['resolved_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_listing_reports_listing_id'), 'listing_reports', ['listing_id'], unique=False)
    op.create_index(op.f('ix_listing_reports_reporter_id'), 'listing_reports', ['reporter_id'], unique=False)
    op.create_index(op.f('ix_listing_reports_status'), 'listing_reports', ['status'], unique=False)
    op.create_index(op.f('ix_listing_reports_created_at'), 'listing_reports', ['created_at'], unique=False)

    op.create_table(
        'need_offers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('need_id', sa.Integer(), nullable=False),
        sa.Column('listing_id', sa.Integer(), nullable=False),
        sa.Column('offerer_id', sa.Integer(), nullable=False),
        sa.Column('message', sa.String(length=300), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column('interest_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('decided_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['need_id'], ['needs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['offerer_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['interest_id'], ['interests.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('need_id', 'listing_id', name='uq_need_offer_need_listing'),
    )
    op.create_index(op.f('ix_need_offers_need_id'), 'need_offers', ['need_id'], unique=False)
    op.create_index(op.f('ix_need_offers_listing_id'), 'need_offers', ['listing_id'], unique=False)
    op.create_index(op.f('ix_need_offers_offerer_id'), 'need_offers', ['offerer_id'], unique=False)
    op.create_index(op.f('ix_need_offers_status'), 'need_offers', ['status'], unique=False)


def downgrade() -> None:
    op.drop_table('need_offers')
    op.drop_table('listing_reports')
