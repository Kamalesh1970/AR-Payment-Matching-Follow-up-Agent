from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import ForbiddenError, UnauthorizedError
from app.models import User
from app.services.auth import decode_access_token


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif "remit_access" in request.cookies:
        token = request.cookies["remit_access"]

    if not token:
        raise UnauthorizedError("UNAUTHORIZED", "Missing authentication token")

    payload = decode_access_token(token, settings)
    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise UnauthorizedError("UNAUTHORIZED", "User no longer exists")
    if not user.is_active:
        raise ForbiddenError("USER_INACTIVE", "User account is deactivated")
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    allowed = set(allowed_roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise ForbiddenError(
                "FORBIDDEN",
                f"Role '{user.role}' cannot perform this action",
            )
        return user

    return _checker


def actor_label(user: User) -> str:
    return f"user:{user.id}:{user.email}"

