import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from sqlalchemy.orm import Session

from app.config import Settings
from app.exceptions import ForbiddenError, TooManyRequestsError, UnauthorizedError
from app.models import RefreshToken, User
from app.services.audit import record_audit

VALID_ROLES = {"VIEWER", "ANALYST", "APPROVER", "ADMIN"}


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user: User, settings: Settings) -> str:
    now = _now_utc()
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("TOKEN_EXPIRED", "Access token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("INVALID_TOKEN", "Invalid access token") from exc

    if payload.get("type") != "access" or "sub" not in payload:
        raise UnauthorizedError("INVALID_TOKEN", "Invalid access token payload")
    return payload


def create_refresh_token(
    db: Session, user: User, settings: Settings, family_id: str | None = None
) -> tuple[str, RefreshToken]:
    raw = secrets.token_urlsafe(48)
    fam = family_id or secrets.token_hex(16)
    rt = RefreshToken(
        user_id=user.id,
        family_id=fam,
        token_hash=_hash_token(raw),
        expires_at=_now_utc() + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(rt)
    db.flush()
    return raw, rt


def authenticate_user(
    db: Session,
    email: str,
    password: str,
    settings: Settings,
    client_ip: str = "unknown",
) -> User:
    norm_email = email.strip().lower()
    user = db.query(User).filter(User.email == norm_email).first()
    if user is None:
        record_audit(
            db,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=norm_email,
            after={"reason": "unknown_email", "ip": client_ip},
            actor="anonymous",
        )
        db.commit()
        raise UnauthorizedError("INVALID_CREDENTIALS", "Invalid email or password")

    now = _now_utc()
    locked_until = _as_utc(user.locked_until)
    if locked_until and locked_until > now:
        raise TooManyRequestsError("Account temporarily locked due to repeated failed logins")

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.login_max_attempts:
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            record_audit(
                db,
                action="ACCOUNT_LOCKED",
                entity_type="user",
                entity_id=user.id,
                after={"failed_attempts": user.failed_login_attempts, "ip": client_ip},
                actor=f"user:{user.id}",
            )
        else:
            record_audit(
                db,
                action="LOGIN_FAILED",
                entity_type="user",
                entity_id=user.id,
                after={"failed_attempts": user.failed_login_attempts, "ip": client_ip},
                actor=f"user:{user.id}",
            )
        db.commit()
        raise UnauthorizedError("INVALID_CREDENTIALS", "Invalid email or password")

    if not user.is_active:
        raise ForbiddenError("USER_INACTIVE", "User account is deactivated")

    user.failed_login_attempts = 0
    user.locked_until = None
    record_audit(
        db,
        action="LOGIN_SUCCESS",
        entity_type="user",
        entity_id=user.id,
        after={"role": user.role, "ip": client_ip},
        actor=f"user:{user.id}",
    )
    db.commit()
    return user


def rotate_refresh_token(db: Session, raw_token: str, settings: Settings) -> tuple[User, str, str]:
    token_hash = _hash_token(raw_token)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if rt is None:
        raise UnauthorizedError("INVALID_REFRESH_TOKEN", "Invalid refresh token")

    now = _now_utc()
    if rt.revoked_at is not None:
        # Token reuse detected: revoke entire family
        db.query(RefreshToken).filter(
            RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now}, synchronize_session=False)
        record_audit(
            db,
            action="REFRESH_TOKEN_REUSE",
            entity_type="user",
            entity_id=rt.user_id,
            after={"family_id": rt.family_id},
            actor=f"user:{rt.user_id}",
        )
        db.commit()
        raise UnauthorizedError("TOKEN_REUSE", "Refresh token reuse detected; session revoked")

    expires_at = _as_utc(rt.expires_at)
    if expires_at is None or expires_at <= now:
        raise UnauthorizedError("REFRESH_EXPIRED", "Refresh token has expired")

    user = db.query(User).filter(User.id == rt.user_id).first()
    if user is None or not user.is_active:
        raise ForbiddenError("USER_INACTIVE", "User account is deactivated")

    new_raw, new_rt = create_refresh_token(db, user, settings, family_id=rt.family_id)
    rt.revoked_at = now
    rt.replaced_by_id = new_rt.id
    db.commit()

    access = create_access_token(user, settings)
    return user, access, new_raw


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    token_hash = _hash_token(raw_token)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if rt is not None and rt.revoked_at is None:
        rt.revoked_at = _now_utc()
        db.commit()
