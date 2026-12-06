"""System settings, provider configuration (masked secrets), and channel tests."""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SystemSetting, User
from app.schemas import SystemSettingUpdate
from app.security import get_client_ip, get_current_user, record_audit_log, require_roles
from app.services.notifications import (
    _get_runtime_comm_config,
    get_channel_status_summary,
    send_smtp_email,
    send_twilio_sms,
)

router = APIRouter(prefix="/api/settings", tags=["System Settings"])

SECRET_FIELDS = {"smtp_password", "twilio_auth_token", "whatsapp_api_token"}


def _mask_dict(data: dict) -> dict:
    masked = dict(data)
    for k in SECRET_FIELDS:
        if k in masked and masked[k]:
            masked[k] = "••••••••"
    return masked


class TestEmailRequest(BaseModel):
    to_email: str


class TestSmsRequest(BaseModel):
    to_phone: str


@router.get("")
def list_settings(
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).order_by(SystemSetting.category, SystemSetting.key).all()
    return [
        {
            "key": r.key,
            "value_json": _mask_dict(r.value_json or {}) if r.is_secret else (r.value_json or {}),
            "category": r.category,
            "is_secret": r.is_secret,
            "description": r.description,
            "updated_at": r.updated_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/channels")
def get_channels(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_channel_status_summary(db)


@router.put("/{key}")
def upsert_setting(
    key: str,
    payload: SystemSettingUpdate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    incoming = dict(payload.value_json)
    is_secret = key in ("smtp_config", "sms_config", "whatsapp_config")
    category = "NOTIFICATIONS" if is_secret else "GENERAL"

    if row:
        # Preserve masked secret values if user did not change them
        existing_val = dict(row.value_json or {})
        for sf in SECRET_FIELDS:
            if incoming.get(sf) == "••••••••" and sf in existing_val:
                incoming[sf] = existing_val[sf]
        row.value_json = incoming
        row.updated_by = current_user.id
    else:
        row = SystemSetting(
            key=key,
            value_json=incoming,
            category=category,
            is_secret=is_secret,
            description=f"Runtime configuration for {key}",
            updated_by=current_user.id,
        )
        db.add(row)

    record_audit_log(
        db,
        action="SETTING_UPDATED",
        resource_type="SystemSetting",
        resource_id=key,
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Setting '{key}' saved", "key": key}


@router.post("/test-email")
def test_email_delivery(
    payload: TestEmailRequest,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    cfg = _get_runtime_comm_config(db)
    status_str, resp_txt, err = send_smtp_email(
        cfg,
        payload.to_email,
        "CROWDRESCUE – SMTP Verification Test",
        "This is a real SMTP delivery verification message from CrowdRescue Emergency Operations.",
    )
    return {
        "delivery_status": status_str,
        "provider_response": resp_txt,
        "error": err,
    }


@router.post("/test-sms")
def test_sms_delivery(
    payload: TestSmsRequest,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    cfg = _get_runtime_comm_config(db)
    status_str, resp_txt, err = send_twilio_sms(
        cfg,
        payload.to_phone,
        "CrowdRescue SMS test notification: integration verified.",
    )
    return {
        "delivery_status": status_str,
        "provider_response": resp_txt,
        "error": err,
    }
