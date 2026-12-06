from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.db import get_db
from app.models import User
from app.services.auth import (
    authenticate_user,
    create_access_token,
    create_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(..., examples=["analyst@remit.local"])
    password: str = Field(..., examples=["Analyst123!"])


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    is_active: bool


def _user_out(user: User) -> dict:
    return UserOut(
        id=user.id, email=user.email, role=user.role, is_active=user.is_active
    ).model_dump()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=dict)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user = authenticate_user(db, body.email, body.password, settings, client_ip=_client_ip(request))
    access = create_access_token(user, settings)
    refresh, _ = create_refresh_token(db, user, settings)
    db.commit()

    response.set_cookie(
        key="remit_refresh",
        value=refresh,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=settings.refresh_token_expire_days * 86400,
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": _user_out(user),
    }


@router.post("/refresh", response_model=dict)
def refresh_token(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    raw = (body.refresh_token if body and body.refresh_token else "") or request.cookies.get(
        "remit_refresh", ""
    )
    user, new_access, new_refresh = rotate_refresh_token(db, raw, settings)
    response.set_cookie(
        key="remit_refresh",
        value=new_refresh,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=settings.refresh_token_expire_days * 86400,
    )
    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "user": _user_out(user),
    }


@router.post("/logout", response_model=dict)
def logout(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    db: Session = Depends(get_db),
) -> dict:
    raw = (body.refresh_token if body and body.refresh_token else "") or request.cookies.get(
        "remit_refresh", ""
    )
    if raw:
        revoke_refresh_token(db, raw)
    response.delete_cookie("remit_refresh")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(id=user.id, email=user.email, role=user.role, is_active=user.is_active)
