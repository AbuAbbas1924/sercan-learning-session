import logging
import os
from contextlib import asynccontextmanager

from auth1 import security as auth1_sec
from auth3 import security as auth3_sec
from engine import async_engine, init_db
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from auth1.routing_auth import router as auth1_router
from auth2.router import router as auth2_router
from auth3.router import router as auth3_router
from session import db_dep
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

# Initialize PostgreSQL on startup and close both clients on shutdown.
@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        yield
    finally:
        try:
            await auth1_sec.redis.aclose()
            await auth3_sec.redis.aclose()
        finally:
            await async_engine.dispose()

app = FastAPI(lifespan=lifespan)
app.include_router(auth1_router)
app.include_router(auth2_router)
app.include_router(auth3_router)


# Turn Redis errors during a request into an HTTP 503 response.
@app.exception_handler(RedisError)
async def redis_unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Session store unavailable"})

# Check that the app can answer a request.
@app.get('/')
def test():
    return {"test": "<=|-_-|=>"} 

# Check that a route can use the PostgreSQL session dependency.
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

# Show whether the test environment variable reached the app.
@app.get("/test-env")
def test_env():
    return {"env_test": os.getenv("ENV_TEST", "ENV_TEST is missing")}
