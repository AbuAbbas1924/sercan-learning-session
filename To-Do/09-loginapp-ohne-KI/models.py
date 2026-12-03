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
class User(SQLModel, table=True):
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
class UserCreate(SQLModel):
    # my old version:
    # email: str
    # password: str
    # new: validate the email format and reject an empty password before registration.
    email: EmailStr
    password: str = Field(min_length=1)

# response data / public user response
class UserRead(SQLModel):
    id: int
    email: str
    created_at: datetime | None

# login input / request
class UserLogin(SQLModel):
    # my old version:
    # email: str
    # password: str
    # new: use the same input validation for registration and login.
    email: EmailStr
    password: str = Field(min_length=1)

# login response
class TokenResponse(SQLModel):
    access_token: str
    token_type: str = "bearer"
