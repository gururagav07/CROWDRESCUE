"""Emergency alert engine with deduplication, cooldowns, and escalation."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import EmergencyAlert, SystemSetting
from app.services.notifications import dispatch_alert_notifications

logger = logging.getLogger("crowdrescue.alerts")


def _get_int_setting(db: Session, key: str, default: int) -> int:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if row and isinstance(row.value_json, dict) and "value" in row.value_json:
        try:
            return int(row.value_json["value"])
        except (TypeError, ValueError):
            pass
    return default


def raise_or_update_alert(
    db: Session,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    recommended_action: str,
    camera_id: Optional[int] = None,
    location_id: Optional[int] = None,
    zone_id: Optional[int] = None,
    people_detected: int = 0,
    risk_score: float = 0.0,
    snapshot_path: Optional[str] = None,
    ws_broadcaster: Optional[Any] = None,
) -> Optional[EmergencyAlert]:
    """Create a new emergency alert or deduplicate/escalate an active matching alert."""
    settings = get_settings()
    cooldown_sec = _get_int_setting(db, "alert_cooldown_seconds", settings.ALERT_COOLDOWN_SECONDS)
    escalation_sec = _get_int_setting(db, "alert_escalation_seconds", settings.ALERT_ESCALATION_SECONDS)

    dedup_key = f"{alert_type}:{camera_id or 0}:{zone_id or 0}"
    now = datetime.now(timezone.utc)

    existing = (
        db.query(EmergencyAlert)
        .filter(
            EmergencyAlert.deduplication_key == dedup_key,
            EmergencyAlert.status.in_(["ACTIVE", "ACKNOWLEDGED", "INVESTIGATING"]),
        )
        .order_by(EmergencyAlert.detected_at.desc())
        .first()
    )

    if existing:
        existing.occurrence_count += 1
        existing.people_detected = max(existing.people_detected, people_detected)
        existing.risk_score = max(existing.risk_score, risk_score)
        existing.updated_at = now
        if snapshot_path:
            existing.snapshot_path = snapshot_path

        last_updated = existing.updated_at or existing.detected_at
        if last_updated.tzinfo is None:
            last_updated = last_updated.replace(tzinfo=timezone.utc)
        detected_at = existing.detected_at
        if detected_at.tzinfo is None:
            detected_at = detected_at.replace(tzinfo=timezone.utc)

        # Escalate unacknowledged HIGH/CRITICAL alerts after escalation_sec
        if (
            existing.status == "ACTIVE"
            and existing.escalation_level < 3
            and (now - detected_at) >= timedelta(seconds=escalation_sec * existing.escalation_level)
        ):
            existing.escalation_level += 1
            if existing.severity == "HIGH":
                existing.severity = "CRITICAL"
            existing.title = f"[ESCALATED L{existing.escalation_level}] {title}"
            db.flush()
            dispatch_alert_notifications(db, existing, ws_broadcaster=ws_broadcaster)
            logger.warning("Escalated alert %s to level %d", existing.alert_code, existing.escalation_level)
        else:
            # Within cooldown window — skip sending repeated external notifications
            if (now - detected_at) < timedelta(seconds=cooldown_sec):
                db.flush()
                return existing

        db.flush()
        return existing

    # Check if there was a recently resolved/false-alarm alert within cooldown to avoid flapping
    recent_closed = (
        db.query(EmergencyAlert)
        .filter(
            EmergencyAlert.deduplication_key == dedup_key,
            EmergencyAlert.updated_at >= now - timedelta(seconds=max(15, cooldown_sec // 2)),
        )
        .first()
    )
    if recent_closed:
        return None

    alert_code = f"ALT-{now.strftime('%H%M%S')}-{uuid.uuid4().hex[:5].upper()}"
    alert = EmergencyAlert(
        alert_code=alert_code,
        alert_type=alert_type,
        severity=severity,
        camera_id=camera_id,
        location_id=location_id,
        zone_id=zone_id,
        people_detected=people_detected,
        risk_score=round(risk_score, 2),
        title=title,
        description=description,
        recommended_action=recommended_action,
        status="ACTIVE",
        deduplication_key=dedup_key,
        occurrence_count=1,
        escalation_level=1,
        snapshot_path=snapshot_path,
        detected_at=now,
        updated_at=now,
    )
    db.add(alert)
    db.flush()

    dispatch_alert_notifications(db, alert, ws_broadcaster=ws_broadcaster)
    logger.info("Created %s alert %s (%s)", severity, alert_code, alert_type)
    return alert
