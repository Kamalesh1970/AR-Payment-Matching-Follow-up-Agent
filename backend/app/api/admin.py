from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import actor_label, require_roles
from app.db import get_db
from app.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.models import User
from app.seed.data import reset_and_seed
from app.services.audit import record_audit
from app.services.auth import VALID_ROLES, hash_password

router = APIRouter(tags=["admin"])


class CreateUserRequest(BaseModel):
    email: str
    password: str
    role: str = "VIEWER"


class UpdateUserRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None


@router.post("/admin/reset-demo", response_model=dict)
def reset_demo_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ADMIN")),
) -> dict:
    counts = reset_and_seed(db)
    record_audit(
        db,
        action="RESET_DEMO",
        entity_type="system",
        entity_id="demo",
        after=counts,
        actor=actor_label(user),
    )
    db.commit()
    return {"status": "reset", "counts": counts}


@router.get("/admin/users", response_model=list[dict])
def list_users(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
) -> list[dict]:
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "role": u.role,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.post("/admin/users", response_model=dict)
def create_user(
    body: CreateUserRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> dict:
    role = body.role.upper()
    if role not in VALID_ROLES:
        raise ValidationDomainError(f"Invalid role: {body.role}")
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise ConflictError("USER_EXISTS", f"User {email} already exists")
    u = User(email=email, password_hash=hash_password(body.password), role=role)
    db.add(u)
    db.flush()
    record_audit(
        db,
        action="CREATE_USER",
        entity_type="user",
        entity_id=u.id,
        after={"email": u.email, "role": u.role},
        actor=actor_label(admin),
    )
    db.commit()
    return {"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active}


@router.patch("/admin/users/{user_id}", response_model=dict)
def update_user(
    user_id: int,
    body: UpdateUserRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
) -> dict:
    u = db.query(User).filter(User.id == user_id).first()
    if u is None:
        raise NotFoundError("User", user_id)
    before = {"role": u.role, "is_active": u.is_active}
    if body.role is not None:
        role = body.role.upper()
        if role not in VALID_ROLES:
            raise ValidationDomainError(f"Invalid role: {body.role}")
        u.role = role
    if body.is_active is not None:
        u.is_active = body.is_active
    record_audit(
        db,
        action="UPDATE_USER",
        entity_type="user",
        entity_id=u.id,
        before=before,
        after={"role": u.role, "is_active": u.is_active},
        actor=actor_label(admin),
    )
    db.commit()
    return {"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active}
