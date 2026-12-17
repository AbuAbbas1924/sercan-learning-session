from datetime import datetime  # Type for creation and modification timestamps.

from pydantic import EmailStr
from sqlalchemy import (  # func calls SQL functions; text defines SQL expressions.
    func,
    text,
)
from sqlmodel import (  # Field configures fields; SQLModel defines models.
    Field,
    SQLModel,
)


# database table
class User3(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True)
    password_hash: str
    created_at: datetime | None = Field(
        default=None, sa_column_kwargs={"server_default": text("now()")}
    )
    modified_at: datetime | None = Field(
        default=None,
        sa_column_kwargs={"server_default": text("now()"), "onupdate": func.now()},
    )

# registration input / request
class UserCreate3(SQLModel):
    email: EmailStr
    password: str = Field(min_length=1)

# response data / public user response
class UserRead3(SQLModel):
    id: int
    email: str
    created_at: datetime | None

# login input / request
class UserLogin3(SQLModel):
    email: EmailStr
    password: str = Field(min_length=1)

# login response
class TokenResponse3(SQLModel):
    access_token: str
    token_type: str = "bearer"


class ForgotPassword3(SQLModel):
    email: EmailStr


class ResetPassword3(SQLModel):
    token: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=256)
