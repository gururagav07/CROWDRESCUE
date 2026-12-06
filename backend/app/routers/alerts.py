"""Emergency alerts, incident management, response teams, recipients, and risk logs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AlertRecipient,
    Camera,
    CrowdRiskEvent,
    EmergencyAlert,
    IncidentReport,
    Location,
    MonitoringZone,
    Notification,
    ResponseTeam,
    User,
)
from app.schemas import AlertActionRequest, AlertRecipientCreate, IncidentReportCreate, ResponseTeamCreate
from app.security import get_client_ip, get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api", tags=["Emergency Management"])


@router.get("/alerts")
def list_alerts(
    status_filter: Optional[str] = None,
    severity: Optional[str] = None,
    alert_type: Optional[str] = None,
    limit: int = 100,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(EmergencyAlert)
    if status_filter:
        q = q.filter(EmergencyAlert.status == status_filter)
    if severity:
        q = q.filter(EmergencyAlert.severity == severity)
    if alert_type:
        q = q.filter(EmergencyAlert.alert_type == alert_type)
    alerts = q.order_by(EmergencyAlert.detected_at.desc()).limit(min(limit, 300)).all()

    loc_map = {l.id: l.name for l in db.query(Location).all()}
    cam_map = {c.id: {"code": c.camera_code, "name": c.name} for c in db.query(Camera).all()}
    zone_map = {z.id: z.name for z in db.query(MonitoringZone).all()}
    team_map = {t.id: t.name for t in db.query(ResponseTeam).all()}

    return [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "camera_id": a.camera_id,
            "camera_code": cam_map.get(a.camera_id, {}).get("code", "SYSTEM"),
            "camera_name": cam_map.get(a.camera_id, {}).get("name", "System"),
            "location_id": a.location_id,
            "location_name": loc_map.get(a.location_id, "Unassigned"),
            "zone_id": a.zone_id,
            "zone_name": zone_map.get(a.zone_id, "General"),
            "people_detected": a.people_detected,
            "risk_score": a.risk_score,
            "title": a.title,
            "description": a.description,
            "recommended_action": a.recommended_action,
            "status": a.status,
            "occurrence_count": a.occurrence_count,
            "escalation_level": a.escalation_level,
            "assigned_team_id": a.assigned_team_id,
            "assigned_team_name": team_map.get(a.assigned_team_id) if a.assigned_team_id else None,
            "snapshot_path": a.snapshot_path,
            "detected_at": a.detected_at.isoformat(),
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        }
        for a in alerts
    ]


@router.post("/alerts/{alert_id}/action")
def update_alert_status(
    alert_id: int,
    payload: AlertActionRequest,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR", "OPERATOR", "RESPONDER")),
    db: Session = Depends(get_db),
):
    alert = db.query(EmergencyAlert).filter(EmergencyAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    allowed = {"ACKNOWLEDGED", "INVESTIGATING", "CONFIRMED", "FALSE_ALARM", "RESOLVED"}
    new_status = payload.status.upper()
    if new_status not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of {sorted(allowed)}")

    now = datetime.now(timezone.utc)
    alert.status = new_status
    if new_status == "ACKNOWLEDGED" and alert.acknowledged_at is None:
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = now
    if new_status in ("RESOLVED", "FALSE_ALARM"):
        alert.resolved_at = now
        if alert.assigned_team_id:
            team = db.query(ResponseTeam).filter(ResponseTeam.id == alert.assigned_team_id).first()
            if team:
                team.status = "AVAILABLE"

    if payload.assigned_team_id is not None:
        team = db.query(ResponseTeam).filter(ResponseTeam.id == payload.assigned_team_id).first()
        if not team:
            raise HTTPException(status_code=404, detail="Response team not found")
        alert.assigned_team_id = team.id
        if new_status not in ("RESOLVED", "FALSE_ALARM"):
            team.status = "DISPATCHED"

    if payload.notes:
        db.add(
            IncidentReport(
                alert_id=alert.id,
                responder_id=alert.assigned_team_id,
                created_by_user_id=current_user.id,
                verification_outcome=new_status,
                summary=payload.notes,
                actions_taken=f"Status transitioned to {new_status}",
            )
        )

    record_audit_log(
        db,
        action=f"ALERT_{new_status}",
        resource_type="EmergencyAlert",
        resource_id=str(alert.id),
        details={"alert_code": alert.alert_code, "team_id": payload.assigned_team_id},
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Alert {alert.alert_code} updated to {new_status}", "status": new_status}


@router.get("/risk-events")
def list_risk_events(
    limit: int = 80,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(CrowdRiskEvent).order_by(CrowdRiskEvent.detected_at.desc()).limit(min(limit, 300)).all()
    zone_map = {z.id: z.name for z in db.query(MonitoringZone).all()}
    loc_map = {l.id: l.name for l in db.query(Location).all()}
    return [
        {
            "id": r.id,
            "location": loc_map.get(r.location_id, ""),
            "zone": zone_map.get(r.zone_id, "General"),
            "risk_score": r.risk_score,
            "risk_category": r.risk_category,
            "density_psm": r.density_psm,
            "occupancy_pct": r.occupancy_pct,
            "avg_flow_speed": r.avg_flow_speed,
            "surge_index": r.surge_index,
            "compression_index": r.compression_index,
            "blocked_exit_flag": r.blocked_exit_flag,
            "fall_detected_flag": r.fall_detected_flag,
            "reason": r.reason,
            "recommended_response": r.recommended_response,
            "requires_human_verification": r.requires_human_verification,
            "detected_at": r.detected_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/incidents")
def list_incidents(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(IncidentReport).order_by(IncidentReport.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "alert_id": r.alert_id,
            "responder_id": r.responder_id,
            "verification_outcome": r.verification_outcome,
            "summary": r.summary,
            "actions_taken": r.actions_taken,
            "assistance_notes": r.assistance_notes,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_incident_report(
    payload: IncidentReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(EmergencyAlert).filter(EmergencyAlert.id == payload.alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    rep = IncidentReport(
        alert_id=payload.alert_id,
        responder_id=payload.responder_id or alert.assigned_team_id,
        created_by_user_id=current_user.id,
        verification_outcome=payload.verification_outcome,
        summary=payload.summary,
        actions_taken=payload.actions_taken,
        assistance_notes=payload.assistance_notes,
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return {"id": rep.id, "message": "Incident report submitted"}


@router.get("/teams")
def list_teams(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(ResponseTeam).order_by(ResponseTeam.id).all()


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    payload: ResponseTeamCreate,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    team = ResponseTeam(**payload.model_dump())
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


@router.get("/recipients")
def list_recipients(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(AlertRecipient).order_by(AlertRecipient.id).all()


@router.post("/recipients", status_code=status.HTTP_201_CREATED)
def create_recipient(
    payload: AlertRecipientCreate,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    rec = AlertRecipient(**payload.model_dump())
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/recipients/{recipient_id}")
def delete_recipient(
    recipient_id: int,
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    rec = db.query(AlertRecipient).filter(AlertRecipient.id == recipient_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recipient not found")
    db.delete(rec)
    db.commit()
    return {"message": "Recipient deleted"}


@router.get("/notifications")
def list_notifications(limit: int = 100, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).order_by(Notification.sent_at.desc()).limit(min(limit, 300)).all()
    return [
        {
            "id": n.id,
            "alert_id": n.alert_id,
            "channel": n.channel,
            "recipient_target": n.recipient_target,
            "subject": n.subject,
            "delivery_status": n.delivery_status,
            "provider_response": n.provider_response,
            "error_message": n.error_message,
            "sent_at": n.sent_at.isoformat(),
        }
        for n in rows
    ]
