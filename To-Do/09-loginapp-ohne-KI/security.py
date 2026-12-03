import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

logger = logging.getLogger(__name__)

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

async def create_token(user_id: int, expires_in: timedelta = timedelta(minutes=2)) -> str:
    # new: calculate both timestamps from the same issue time.
    now = datetime.now(UTC)
    payload = {
        "user_id": user_id,
        "iat": now,
        "exp": now + expires_in,
    }
    return await asyncio.to_thread(jwt.encode, payload, JWT_KEY, algorithm="HS256")

# my old version: verified the token and added display-only time calculations.
# async def verify_token(token: str):
#     payload = await asyncio.to_thread(jwt.decode, token, JWT_KEY, algorithms=["HS256"])
#     payload["exp"] = datetime.fromtimestamp(payload["exp"], tz=UTC)
#     payload["retrieve_time"] = payload["exp"] - datetime.now(UTC)
#     return payload

# new: require authentication claims and return the verified payload unchanged.
async def verify_token(token: str):
    return await asyncio.to_thread(
        jwt.decode,
        token,
        JWT_KEY,
        algorithms=["HS256"],
        options={"require": ["exp", "user_id"]},
    )
