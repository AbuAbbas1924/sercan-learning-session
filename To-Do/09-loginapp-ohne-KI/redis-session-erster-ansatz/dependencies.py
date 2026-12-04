from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError

import security
from models import User
from session import db_dep

# new: extract a bearer token from the request's Authorization header.
bearer = HTTPBearer()


# new: verify the caller's token and supply the matching database user.
async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
    session: db_dep,
) -> User:
    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = await security.verify_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized from None

    user_id = payload["user_id"]
    if type(user_id) is not int:
        raise unauthorized

    session_id = payload["jti"]
    if not isinstance(session_id, str):
        raise unauthorized

    try:
        stored_user_id = await security.rds.get(f"session:{session_id}")
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Session store unavailable") from exc
    if stored_user_id != str(user_id):
        raise unauthorized

    user = await session.get(User, user_id)
    if user is None:
        raise unauthorized

    return user


# new: reuse authentication in endpoints, just like db_dep reuses session setup.
current_user_dep = Annotated[User, Depends(get_current_user)]
