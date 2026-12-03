import logging
import os
from contextlib import asynccontextmanager

import security
from engine import async_engine, init_db
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from routing_auth import router
from session import db_dep
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

# new 2.0: close Redis and PostgreSQL connections when the app shuts down.
@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        yield
    finally:
        try:
            await security.redis.aclose()
        finally:
            await async_engine.dispose()

app = FastAPI(lifespan=lifespan)
app.include_router(router)

# new 2.0: return HTTP 503 when a request cannot use the session store.
@app.exception_handler(RedisError)
async def redis_unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Session store unavailable"})

# old-version: without redis
# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     print("Initializing database...")
#     await init_db()
#     yield
#     await async_engine.dispose()

# app = FastAPI(lifespan=lifespan)
# app.include_router(router)



@app.get('/')
def test():
    return {"test": "<=|-_-|=>"} 

# my old version: used the engine directly and returned HTTP 200 on failure.
# @app.get("/test-db")
# async def test_db():
#     try:
#         async with async_engine.connect() as connection:
#             result = await connection.execute(text("SELECT 1"))
#             return {"database_ok": result.scalar_one() == 1}
#     except Exception as exc:
#         print(exc)
#         return {"message": "Not connected"}

# new: one database check exercises the session dependency and reports failures as 503.
@app.get("/test-db")
async def test_db(session: db_dep):
    try:
        result = await session.execute(text("SELECT 1"))
        if result.scalar_one() != 1:
            raise HTTPException(status_code=503, detail="Database check failed")
        return {"database_ok": True}
    except (SQLAlchemyError, OSError, TimeoutError):
        logger.exception("Database check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from None

# test/check env variables
@app.get("/test-env")
def test_env():
    return {"env_test": os.getenv("ENV_TEST", "ENV_TEST is missing")}

# my old version: separate session check; /test-db now covers this too.
# @app.get("/test-session")
# async def test_session(session: db_dep):
#     result = await session.execute(text("SELECT 1"))
#     return {"database_ok": result.scalar_one() == 1}
