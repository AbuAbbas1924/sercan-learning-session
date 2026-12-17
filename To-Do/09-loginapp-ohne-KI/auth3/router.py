from auth3 import password_reset, security
from fastapi import APIRouter, BackgroundTasks, HTTPException
from auth3.models import ForgotPassword3, ResetPassword3
from auth3.models import TokenResponse3, User3, UserCreate3, UserLogin3, UserRead3
from session import db_dep
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

router = APIRouter(prefix="/auth3", tags=["auth3"])

# Register a new user and store their password hash in PostgreSQL.
@router.post("/register", response_model=UserRead3, status_code=201)
async def register(data: UserCreate3, session: db_dep):
    hashed_password = await security.hash_password(data.password)

    user = User3(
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
@router.get("/me", response_model=UserRead3)
async def get_me(user: security.current_user_dep):
    return user

# Look up one user by their database ID.
@router.get("/users/{user_id}", response_model=UserRead3)
async def get_user(user_id: int, session: db_dep):
    user = await session.get(User3, user_id)

    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    return user


# List users with their public response fields.
@router.get("/users", response_model=list[UserRead3])
async def get_users(session: db_dep):
    return (await session.scalars(select(User3))).all()

# Check the password and start a Redis-backed login session.
@router.post("/login", response_model=TokenResponse3)
async def login(data: UserLogin3, session: db_dep):
    result = await session.execute(
        select(User3).where(User3.email == data.email)
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    valid_password = await security.verify_password(
        data.password, user.password_hash
    )
    if not valid_password:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = await security.create_login_session(user)
    return TokenResponse3(access_token=token)


@router.post("/forgot-password", status_code=202)
async def forgot_password(data: ForgotPassword3, session: db_dep, tasks: BackgroundTasks):
    user = await session.scalar(select(User3).where(User3.email == data.email))
    if user is not None:
        token = await password_reset.create_reset_token(user)
        if token:
            tasks.add_task(password_reset.send_reset_email, user.email, token)

    return {"detail": "If the account exists, a reset email will be sent."}


@router.post("/reset-password")
async def reset_password(data: ResetPassword3, session: db_dep):
    user = await password_reset.consume_reset_token(data.token, session)
    user.password_hash = await security.hash_password(data.new_password)
    await session.commit()
    return {"detail": "Password changed. Please log in again."}
