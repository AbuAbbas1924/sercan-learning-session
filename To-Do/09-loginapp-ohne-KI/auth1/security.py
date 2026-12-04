import asyncio
import logging
import os
from datetime import UTC, datetime
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# Read stored user IDs as strings so they can be compared with the JWT user ID.
redis = Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
hasher = PasswordHasher()

SESSION_SECONDS = 120
JWT_KEY = os.environ["JWT_KEY"]
if not JWT_KEY.strip():
    raise ValueError("JWT_KEY must not be empty")


# Hash a password before registration stores it in PostgreSQL.
async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hasher.hash, password)


# Check the submitted password against the stored Argon2 hash.
async def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return await asyncio.to_thread(hasher.verify, stored_hash, password)
    except VerifyMismatchError:
        return False
    except (VerificationError, InvalidHashError):
        logger.exception("Stored password hash could not be verified")
        return False

# Sign a JWT containing the account ID, login ID, and timestamps.
async def create_token(user_id: int, session_id: str, issued_at: int, expires_at: int) -> str:
    payload = {
        "user_id": user_id,
        "jti": session_id,
        "iat": issued_at,
        "exp": expires_at,
    }
    return await asyncio.to_thread(jwt.encode, payload, JWT_KEY, algorithm="HS256")


# Record this login in Redis until the JWT's expiration time.
async def save_session(session_id: str, user_id: int, expires_at: int) -> None:
    await redis.set(f"session:{session_id}", str(user_id), exat=expires_at)


# Give each login its own ID and return its JWT after Redis has saved the session.
async def create_login_session(user_id: int) -> str:
    session_id = uuid4().hex
    issued_at = int(datetime.now(UTC).timestamp())
    expires_at = issued_at + SESSION_SECONDS
    token = await create_token(user_id, session_id, issued_at, expires_at)
    await save_session(session_id, user_id, expires_at)
    return token


# Verify the JWT signature and expiration, then return the required login claims.
async def verify_token(token: str):
    return await asyncio.to_thread(
        jwt.decode,
        token,
        JWT_KEY,
        algorithms=["HS256"],
        options={"require": ["exp", "user_id", "jti"]},
    )


# Check whether Redis still has this login for the user identified in the JWT.
async def session_is_active(session_id: str, user_id: int) -> bool:
    stored_user_id = await redis.get(f"session:{session_id}")
    return stored_user_id == str(user_id)
