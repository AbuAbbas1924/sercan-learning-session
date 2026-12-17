import os

from auth1.models import User
from auth2.models import User2  
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

async_engine = create_async_engine(
    os.environ["DATABASE_URL"],
    echo=True,
    hide_parameters=True,
)

async def init_db():
    async with async_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
