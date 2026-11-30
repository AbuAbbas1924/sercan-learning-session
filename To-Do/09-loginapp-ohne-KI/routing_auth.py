from fastapi import APIRouter
from models import User, UserCreate, UserRead
from security import hash_password
from session import db_dep
from sqlmodel import select

router = APIRouter(prefix="/auth", tags=["auth"])

# --- CRUD ---

# Create: Register a new user and store their hashed password.
@router.post("/register", response_model=UserRead, status_code=201)
async def register(data: UserCreate, session: db_dep):
    hashed_password = await hash_password(data.password)

    user = User(
        email=data.email,
        password_hash=hashed_password,
    )

    session.add(user)
    await session.commit()
    await session.refresh(user)

    return user

@router.get("/users", response_model=list[UserRead])
async def get_users(session: db_dep):
    # users = await session.execute(select(User))
    # return users.scalars().all()
    # return list(await session.scalars(select(User)))
    return (await session.scalars(select(User))).all()
