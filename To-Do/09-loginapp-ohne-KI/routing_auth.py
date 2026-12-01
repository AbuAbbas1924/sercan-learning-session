import security
from fastapi import APIRouter
from models import User, UserCreate, UserLogin, UserRead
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
    await session.commit()
    await session.refresh(user)

    return user
# Read: show current users
@router.get("/users", response_model=list[UserRead])
async def get_users(session: db_dep):
    # users = await session.execute(select(User))
    # return users.scalars().all()
    # return list(await session.scalars(select(User)))
    return (await session.scalars(select(User))).all()

# Check credentials and return an access token.
@router.post("/login")
async def login(data: UserLogin, session: db_dep):
    result = await session.execute(
        select(User).where(User.email == data.email)
    )
    user = result.scalar_one_or_none()

    if user and await security.verify_password(data.password, user.password_hash):
        token = await security.create_token(user.id)
        return {"access_token": token, "token_type": "bearer"}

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