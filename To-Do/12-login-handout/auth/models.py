from datetime import datetime

from sqlalchemy import func, text
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True)
    password_hash: str

    created_at: datetime | None = Field(
        default=None,
        sa_column_kwargs={"server_default": text("now()")},
    )

    modified_at: datetime | None = Field(
        default=None,
        sa_column_kwargs={"server_default": text("now()"), "onupdate": func.now()},
    )