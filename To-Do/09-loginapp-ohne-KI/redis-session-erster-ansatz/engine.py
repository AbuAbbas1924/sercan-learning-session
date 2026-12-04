import os

import models  # Lets SQLModel discover the tables before create_all()  # noqa: F401
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

async_engine = create_async_engine(
    os.environ["DATABASE_URL"],
    echo=True,
)

async def init_db():
    async with async_engine.begin() as conn: 
        await conn.run_sync(SQLModel.metadata.create_all) 