import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# new 2.0: Use the Redis URL from the environment and read stored user IDs as strings.
redis = Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)

# --- Password-Hash ---
hasher = PasswordHasher()

async def hash_password(password: str) -> str:
    # Return the Argon2 hash.
    return await asyncio.to_thread(hasher.hash, password)

# my old version: treated a wrong password and a broken stored hash the same way.
# async def verify_password(password: str, stored_hash: str) -> bool:
#     try:
#         return await asyncio.to_thread(hasher.verify, stored_hash, password)
#     except (VerificationError, InvalidHashError):
#         return False

# new: reject wrong passwords quietly; log other Argon2 failures for investigation.
async def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return await asyncio.to_thread(hasher.verify, stored_hash, password)
    except VerifyMismatchError:
        return False
    except (VerificationError, InvalidHashError):
        logger.exception("Stored password hash could not be verified")
        return False

# --- JWT ---
JWT_KEY = os.environ["JWT_KEY"]
# new: fail clearly if the configuration contains an empty signing key.
if not JWT_KEY.strip():
    raise ValueError("JWT_KEY must not be empty")
# new 2.0: with redis
# Store one Redis entry per login and expire it at the same time as the JWT.
async def create_token(user_id: int, expires_in: timedelta = timedelta(minutes=2)) -> str:
    now = datetime.now(UTC)
    expires_at = int((now + expires_in).timestamp())
    session_id = uuid4().hex

    payload = {
        "user_id": user_id,
        "jti": session_id,
        "iat": now,
        "exp": expires_at,
    }
    token = await asyncio.to_thread(jwt.encode, payload, JWT_KEY, algorithm="HS256")

    await redis.set(f"session:{session_id}", str(user_id), exat=expires_at)
    return token

# also old: without redis
# async def create_token(user_id: int, expires_in: timedelta = timedelta(minutes=2)) -> str:
#     # new: calculate both timestamps from the same issue time.
#     now = datetime.now(UTC)
#     payload = {
#         "user_id": user_id,
#         "iat": now,
#         "exp": now + expires_in,
#     }
#     return await asyncio.to_thread(jwt.encode, payload, JWT_KEY, algorithm="HS256")

# my old version: verified the token and added display-only time calculations.
# async def verify_token(token: str):
#     payload = await asyncio.to_thread(jwt.decode, token, JWT_KEY, algorithms=["HS256"])
#     payload["exp"] = datetime.fromtimestamp(payload["exp"], tz=UTC)
#     payload["retrieve_time"] = payload["exp"] - datetime.now(UTC)
#     return payload

# new 2.0: require authentication claims and return the verified payload unchanged. | added jti in options
async def verify_token(token: str):
    return await asyncio.to_thread(
        jwt.decode,
        token,
        JWT_KEY,
        algorithms=["HS256"],
        options={"require": ["exp", "user_id", "jti"]},
    )
