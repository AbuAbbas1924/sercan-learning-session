import hashlib
import logging
import os
import secrets
import smtplib
from email.message import EmailMessage

from fastapi import HTTPException

from auth3 import security
from auth3.models import User3
from session import db_dep

RESET_SECONDS = 15 * 60
RESEND_SECONDS = 60
logger = logging.getLogger(__name__)


def reset_key(token: str) -> str:
    digest = hashlib.sha256(token.encode()).hexdigest()
    return f"auth3:reset:{digest}"


async def create_reset_token(user: User3) -> str | None:
    # Limit reset emails to one per account per minute.
    allowed = await security.redis.set(
        f"auth3:reset-cooldown:{user.id}", "1", nx=True, ex=RESEND_SECONDS
    )
    if not allowed:
        return None

    token = secrets.token_urlsafe(32)
    account = f"{user.id}:{security.password_version(user)}"
    await security.redis.set(reset_key(token), account, ex=RESET_SECONDS)
    return token


def send_reset_email(email: str, token: str) -> None:
    # Development only. Mailpit captures the message inside the Docker network.
    message = EmailMessage()
    message["From"] = "login@example.com"
    message["To"] = email
    message["Subject"] = "Reset your password"
    message.set_content(
        f"Your single-use reset token expires in 15 minutes.\n\n{token}\n\n"
        "If you did not request this, ignore this email."
    )
    try:
        host = os.environ["MAIL_CONTAINER"]
        port = int(os.environ["MAIL_SMTP_PORT"])
        with smtplib.SMTP(host, port, timeout=5) as smtp:
            smtp.send_message(message)
    except OSError:
        logger.error("Could not send reset email. Check the Mailpit container.")


async def consume_reset_token(token: str, session: db_dep) -> User3:
    # GETDEL reads and removes the token in one Redis operation.
    account = await security.redis.getdel(reset_key(token))
    if account is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user_id, version = account.split(":")
    # Serialize simultaneous resets with different tokens for the same account.
    user = await session.get(User3, int(user_id), with_for_update=True)
    if user is None or security.password_version(user) != version:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    return user
