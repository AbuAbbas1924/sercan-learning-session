from typing import Annotated

import jwt
from auth1 import security
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from auth1.models import User
from session import db_dep

# Extract the bearer token from the request's Authorization header.
bearer = HTTPBearer()


# Verify the token and Redis session before loading the account from PostgreSQL.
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

    if not await security.session_is_active(payload["jti"], user_id):
        raise unauthorized

    user = await session.get(User, user_id)
    if user is None:
        raise unauthorized

    return user


# Run the same authentication check in any route that needs the current user.
current_user_dep = Annotated[User, Depends(get_current_user)]
