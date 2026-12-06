"""Authentication, user management, roles, and audit log endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import AuditLog, Role, User
from app.schemas import LoginRequest, RoleOut, TokenResponse, UserCreate, UserOut, UserUpdate
from app.security import (
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    record_audit_log,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.username == payload.username.strip())
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="LOGIN_FAILED",
            resource_type="User",
            resource_id=payload.username,
            ip_address=get_client_ip(request),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="LOGIN_SUCCESS",
        resource_type="User",
        resource_id=str(user.id),
        user=user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.username, user.role.name)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record_audit_log(
        db,
        action="LOGOUT",
        resource_type="User",
        resource_id=str(current_user.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.get("/roles", response_model=List[RoleOut])
def list_roles(
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    return db.query(Role).order_by(Role.id).all()


@router.get("/users", response_model=List[UserOut])
def list_users(
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    return db.query(User).options(joinedload(User.role)).order_by(User.id).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter((User.username == payload.username) | (User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")

    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail="Unknown role")

    user = User(
        username=payload.username.strip(),
        email=payload.email.strip().lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        assigned_location_id=payload.assigned_location_id,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        action="USER_CREATED",
        resource_type="User",
        resource_id=str(user.id),
        details={"username": user.username, "role": role.name},
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.email is not None:
        user.email = payload.email.lower()
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.assigned_location_id is not None:
        user.assigned_location_id = payload.assigned_location_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.role_name is not None:
        role = db.query(Role).filter(Role.name == payload.role_name).first()
        if not role:
            raise HTTPException(status_code=400, detail="Unknown role")
        user.role_id = role.id

    record_audit_log(
        db,
        action="USER_UPDATED",
        resource_type="User",
        resource_id=str(user.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 100,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()
    return [
        {
            "id": l.id,
            "user_id": l.user_id,
            "username": l.username,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details_json,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
