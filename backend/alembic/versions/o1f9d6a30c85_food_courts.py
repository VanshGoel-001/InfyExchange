"""Food courts for Night Cravings.

One new table the previous revision's code never touches, filled with the campus list the project owner
supplied on 2026-12-09 (collected from public posts and guides, so an admin should check the times).
Courts that are closed or not open to trainees are kept but switched off.

Revision ID: o1f9d6a30c85
Revises: n0e8c5f29b74
"""

import json
from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "o1f9d6a30c85"
down_revision: Union[str, Sequence[str], None] = "n0e8c5f29b74"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")
MEALS = "07:00-10:30, 12:00-14:30, 19:00-21:00"


def _week(weekdays: str, saturday: str = "", sunday: str = "") -> dict[str, str]:
    return {**{day: weekdays for day in WEEKDAYS}, "saturday": saturday, "sunday": sunday}


# name, location, hours, note, shown
COURTS = [
    ("Arena", "Between the cricket ground, amphitheatre and GEC 1", _week(MEALS), "Two floors. Closed at weekends.", True),
    ("Enroute · FC8", "Near the multi-level parking", _week("00:00-24:00", "10:00-12:00"), "Only the MDP counter runs all night, on weekdays.", True),
    ("Fiesta · FC7", "Near Gate 2", _week(MEALS, MEALS, MEALS), "Domino's and an ATM.", True),
    ("Floating Restaurant", "Behind the reception block", _week("07:30-21:30", "07:30-21:30", "07:30-21:30"), "Paid buffet. Booking ahead helps.", True),
    ("ILI Food Zone", "Above Maitri, ILI building", _week("08:00-16:30", "08:00-16:30", "08:00-16:30"), "Vegetarian.", True),
    ("Magna", "GEC 2", _week("07:00-18:00"), "Only bakery and dosa between meals.", True),
    ("Maitri", "Near ECC and the guest houses", _week(MEALS, MEALS, MEALS), "Non-veg on the first floor.", True),
    ("Oasis · FC5", "Near the ECC blocks", _week("07:00-10:30, 19:00-22:00", "07:00-10:30, 19:00-22:00", "07:00-10:30, 19:00-22:00"), "No lunch.", True),
    ("Amoeba", "Near the boys' ECC blocks", {}, "Closed.", False),
    ("Vista", "Near the girls' hostels", {}, "Not open to trainees.", False),
]


def upgrade() -> None:
    table = op.create_table(
        "food_courts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("walk_minutes", sa.Integer(), nullable=True),
        sa.Column("hours_json", sa.Text(), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    now = datetime.utcnow()
    op.bulk_insert(
        table,
        [
            {"name": name, "location": location, "walk_minutes": None, "hours_json": json.dumps(hours), "note": note, "is_active": shown, "created_at": now}
            for name, location, hours, note, shown in COURTS
        ],
    )


def downgrade() -> None:
    op.drop_table("food_courts")
