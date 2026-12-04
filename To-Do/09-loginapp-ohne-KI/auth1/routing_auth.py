from auth1 import security
from auth1.dependencies import current_user_dep
from fastapi import APIRouter, HTTPException
from auth1.models import TokenResponse, User, UserCreate, UserLogin, UserRead
from session import db_dep
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

router = APIRouter(prefix="/auth", tags=["auth"])

# Register a new user and store their password hash in PostgreSQL.
@router.post("/register", response_model=UserRead, status_code=201)
async def register(data: UserCreate, session: db_dep):
    hashed_password = await security.hash_password(data.password)

    user = User(
        email=data.email,
        password_hash=hashed_password,
    )

    session.add(user)
    # Roll back a failed insert and report a duplicate email as HTTP 409.
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="User already exists") from None
        raise
    await session.refresh(user)

    return user

# Return the account supplied by the authentication dependency.
@router.get("/me", response_model=UserRead)
async def get_me(user: current_user_dep):
    return user

# Look up one user by their database ID.
@router.get("/users/{user_id}", response_model=UserRead)
async def get_user(user_id: int, session: db_dep):
    user = await session.get(User, user_id)

    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    return user


# List users with their public response fields.
@router.get("/users", response_model=list[UserRead])
async def get_users(session: db_dep):
    return (await session.scalars(select(User))).all()

# Check the password and start a Redis-backed login session.
@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, session: db_dep):
    result = await session.execute(
        select(User).where(User.email == data.email)
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    valid_password = await security.verify_password(
        data.password, user.password_hash
    )
    if not valid_password:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = await security.create_login_session(user.id)
    return TokenResponse(access_token=token)
