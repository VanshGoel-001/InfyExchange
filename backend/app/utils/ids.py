"""Integer ids as the database stores them.

Every id column is a PostgreSQL ``integer`` (1..2_147_483_647). A larger number in a path, query or body used to
reach the database and fail there with "integer out of range", a 500. Bounding it here answers a 422 instead.
"""

from typing import Annotated

from fastapi import Path
from pydantic import Field

INT32_MAX = 2_147_483_647

PathId = Annotated[int, Path(ge=1, le=INT32_MAX)]
BodyId = Annotated[int, Field(ge=1, le=INT32_MAX)]
