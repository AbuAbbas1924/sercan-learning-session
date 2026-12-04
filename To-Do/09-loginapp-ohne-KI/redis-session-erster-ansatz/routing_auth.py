import security
from fastapi import APIRouter, HTTPException
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from dependencies import current_user_dep
from models import TokenResponse, User, UserCreate, UserLogin, UserRead
from session import db_dep
from sqlmodel import select

router = APIRouter(prefix="/auth", tags=["auth"])

# --- CRUD ---

# Create: Register a new user and store their hashed password.
@router.post("/register", response_model=UserRead, status_code=201)
async def register(data: UserCreate, session: db_dep):
    hashed_password = await security.hash_password(data.password)

    user = User(
        email=data.email,
        password_hash=hashed_password,
    )

    session.add(user)
    # my old version: await session.commit()
    # new: roll back a failed insert and report a unique-key conflict as HTTP 409.
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="User already exists") from None
        raise
    await session.refresh(user)

    return user

# new: only the verified caller can retrieve their own account through /auth/me.
@router.get("/me", response_model=UserRead)
async def get_me(user: current_user_dep):
    return user

# Read: get 1 user by id
@router.get("/users/{user_id}", response_model=UserRead)
async def get_user(user_id: int, session: db_dep):
    user = await session.get(User, user_id)

    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    return user


# Read: show current users
@router.get("/users", response_model=list[UserRead])
async def get_users(session: db_dep):
    # users = await session.execute(select(User))
    # return users.scalars().all()
    # return list(await session.scalars(select(User)))
    return (await session.scalars(select(User))).all()

# Check credentials and return an access token.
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

    try:
        token = await security.create_token(user.id)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Session store unavailable") from exc
    return TokenResponse(access_token=token)

# later: maybe add HTTPException

# async def login(data: UserLogin, session: db_dep):
#     result = await session.execute(
#         select(User).where(User.email == data.email)
#     )
#     user = result.scalar_one_or_none()

#     if user is None:
#         raise HTTPException(status_code=401, detail="Invalid credentials")

#     if not await security.verify_password(data.password, user.password_hash):
#         raise HTTPException(status_code=401, detail="Invalid credentials")

#     token = await security.create_token(user.id)

#     return {"access_token": token, "token_type": "bearer"}
