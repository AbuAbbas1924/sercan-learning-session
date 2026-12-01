import asyncio
import os
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# --- Password-Hash ---
hasher = PasswordHasher()

async def hash_password(password: str) -> str:
    # Return the Argon2 hash.
    return await asyncio.to_thread(hasher.hash, password)

async def verify_password(password: str, stored_hash: str) -> bool:
    # Verify against the stored hash.
    # Return False when VerifyMismatchError occurs.
    try:
        return await asyncio.to_thread(hasher.verify, stored_hash, password)
    except VerifyMismatchError:
        return False

# --- JWT ---
JWT_KEY = os.environ["JWT_KEY"]

async def create_token(user_id: int, expires_in: timedelta = timedelta(minutes=2),) -> str:
    payload = {
        "user_id": user_id,
        "exp": datetime.now(UTC) + expires_in,
    }
    return await asyncio.to_thread(jwt.encode, payload, JWT_KEY, algorithm="HS256")

async def verify_token(token: str):
    payload = await asyncio.to_thread(jwt.decode, token, JWT_KEY, algorithms=["HS256"])
    payload ["exp"] = datetime.fromtimestamp(payload["exp"], tz=UTC)
    payload["retrieve_time"] = payload["exp"] - datetime.now(UTC)
    return payload

# async def verify_token(token: str):
#     return await asyncio.to_thread(
#         jwt.decode, token, JWT_KEY, algorithms=["HS256"]
#     )