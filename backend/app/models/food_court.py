import json
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class FoodCourt(Base):
    """A campus food court, shown on Night Cravings. Admin-editable.

    `hours_json` holds campus wall-clock opening windows per weekday, for example
    {"monday": "07:00-10:30, 19:00-22:00", "sunday": ""}. An empty or missing day is closed.
    """

    __tablename__ = "food_courts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    walk_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hours_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    @property
    def hours(self) -> dict[str, str]:
        return json.loads(self.hours_json or "{}")

    @hours.setter
    def hours(self, value: dict[str, str]) -> None:
        self.hours_json = json.dumps(value)
