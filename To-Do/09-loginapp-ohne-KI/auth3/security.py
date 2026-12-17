import asyncio
import hashlib
import logging
import os
from datetime import UTC, datetime
from uuid import uuid4
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from auth3.models import User3
from typing import Annotated
from fastapi import Depends, HTTPException
from session import db_dep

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


def password_version(user: User3) -> str:
    # A new Argon2 hash invalidates earlier sessions and pending resets.
    return hashlib.sha256(user.password_hash.encode()).hexdigest()


def session_key(user: User3, session_id: str) -> str:
    return f"auth3:session:{password_version(user)}:{session_id}"


async def save_session(session_id: str, user: User3, expires_at: int) -> None:
    await redis.set(session_key(user, session_id), str(user.id), exat=expires_at)


# Give each login its own ID and return its JWT after Redis has saved the session.
async def create_login_session(user: User3) -> str:
    session_id = uuid4().hex
    issued_at = int(datetime.now(UTC).timestamp())
    expires_at = issued_at + SESSION_SECONDS
    token = await create_token(user.id, session_id, issued_at, expires_at)
    await save_session(session_id, user, expires_at)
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


bearer = HTTPBearer()






def reject_auth() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def read_token_identity(token: str) -> tuple[int, str]:
    try:
        payload = await verify_token(token)
    except jwt.ExpiredSignatureError:
        logger.info("JWT expired")
        raise reject_auth() from None
    except jwt.InvalidSignatureError:
        logger.info("JWT signature verification failed")
        raise reject_auth() from None
    except jwt.MissingRequiredClaimError as exc:
        logger.info("JWT missing required claim: %s", exc.claim)
        raise reject_auth() from None
    except jwt.DecodeError:
        logger.info("JWT could not be decoded")
        raise reject_auth() from None
    except jwt.InvalidTokenError as exc:
        logger.info("JWT validation failed: %s", type(exc).__name__)
        raise reject_auth() from None

    user_id = payload["user_id"]
    if type(user_id) is not int:
        logger.info("JWT user_id claim must be an integer")
        raise reject_auth()

    return user_id, payload["jti"]


async def require_active_session(session_id: str, user: User3) -> None:
    stored_user_id = await redis.get(session_key(user, session_id))
    if stored_user_id is None:
        logger.info("Login session missing from Redis")
        raise reject_auth()

    if stored_user_id != str(user.id):
        logger.warning("Redis session user ID does not match JWT user ID")
        raise reject_auth()


async def load_user(session: db_dep, user_id: int) -> User3:
    user = await session.get(User3, user_id)
    if user is None:
        logger.info("Account for authenticated session is missing from PostgreSQL")
        raise reject_auth()

    return user

async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
    session: db_dep,
) -> User3:
    user_id, session_id = await read_token_identity(credentials.credentials)
    user = await load_user(session, user_id)
    await require_active_session(session_id, user)
    return user


# Run the same authentication check in any route that needs the current user.
current_user_dep = Annotated[User3, Depends(get_current_user)]
