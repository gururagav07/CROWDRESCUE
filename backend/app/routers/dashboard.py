"""Dashboard summary endpoint aggregating real DB and live AI camera metrics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.camera_manager import camera_manager
from app.database import get_db
from app.models import (
    Camera,
    CrowdRiskEvent,
    EmergencyAlert,
    Location,
    MonitoringZone,
    Notification,
    OccupancyHistory,
    PeopleCountEvent,
    User,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    cameras = db.query(Camera).all()
    zones = db.query(MonitoringZone).filter(MonitoringZone.is_active.is_(True)).all()
    locations = db.query(Location).all()

    live_telemetry = camera_manager.get_all_telemetry()
    live_by_cam = {t["camera_id"]: t for t in live_telemetry}

    total_people_detected = sum(t.get("people_detected", 0) for t in live_telemetry)
    active_cameras = sum(1 for c in cameras if c.status == "ONLINE" or c.is_monitoring)
    online_cameras = sum(1 for c in cameras if c.status == "ONLINE")
    offline_cameras = sum(1 for c in cameras if c.status in ("OFFLINE", "ERROR"))

    normal_zones = sum(1 for z in zones if z.risk_level == "NORMAL")
    warning_zones = sum(1 for z in zones if z.risk_level == "MODERATE")
    critical_zones = sum(1 for z in zones if z.risk_level in ("HIGH", "CRITICAL"))

    avg_density = (
        round(sum(z.current_density for z in zones) / len(zones), 3) if zones else 0.0
    )

    active_emergencies = (
        db.query(EmergencyAlert)
        .filter(EmergencyAlert.status.in_(["ACTIVE", "ACKNOWLEDGED", "INVESTIGATING", "CONFIRMED"]))
        .count()
    )
    alerts_today = (
        db.query(EmergencyAlert)
        .filter(EmergencyAlert.detected_at >= today_start)
        .count()
    )

    entries_today = (
        db.query(PeopleCountEvent)
        .filter(PeopleCountEvent.event_type == "ENTRY", PeopleCountEvent.timestamp >= today_start)
        .count()
    )
    exits_today = (
        db.query(PeopleCountEvent)
        .filter(PeopleCountEvent.event_type == "EXIT", PeopleCountEvent.timestamp >= today_start)
        .count()
    )
    total_capacity = sum(z.max_capacity for z in zones) or 1
    occupancy_pct = round((total_people_detected / total_capacity) * 100.0, 1)

    # Crowd density & occupancy time series (last 30 points)
    history_rows = (
        db.query(OccupancyHistory)
        .order_by(OccupancyHistory.timestamp.desc())
        .limit(40)
        .all()
    )
    history_series = [
        {
            "time": row.timestamp.astimezone().strftime("%H:%M:%S"),
            "people": row.people_count,
            "density": row.density_psm,
            "occupancy_pct": row.occupancy_pct,
            "risk_score": row.risk_score,
            "speed": row.avg_speed,
        }
        for row in reversed(history_rows)
    ]

    # Emergency activity timeline
    recent_alerts = (
        db.query(EmergencyAlert)
        .order_by(EmergencyAlert.detected_at.desc())
        .limit(12)
        .all()
    )
    loc_map = {l.id: l.name for l in locations}
    cam_map = {c.id: c.camera_code for c in cameras}
    zone_map = {z.id: z.name for z in zones}

    alert_timeline = [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "status": a.status,
            "location": loc_map.get(a.location_id, "System"),
            "camera": cam_map.get(a.camera_id, "N/A"),
            "zone": zone_map.get(a.zone_id, "General"),
            "people_detected": a.people_detected,
            "risk_score": a.risk_score,
            "detected_at": a.detected_at.isoformat(),
        }
        for a in recent_alerts
    ]

    # Recent notifications
    recent_notifs = (
        db.query(Notification)
        .order_by(Notification.sent_at.desc())
        .limit(10)
        .all()
    )

    return {
        "kpis": {
            "total_people_detected": total_people_detected,
            "active_cameras": active_cameras,
            "total_cameras": len(cameras),
            "total_monitored_zones": len(zones),
            "normal_zones": normal_zones,
            "warning_zones": warning_zones,
            "critical_zones": critical_zones,
            "active_emergencies": active_emergencies,
            "alerts_today": alerts_today,
            "average_crowd_density": avg_density,
            "entries_today": entries_today,
            "exits_today": exits_today,
            "total_capacity": total_capacity,
            "occupancy_pct": occupancy_pct,
            "connectivity": {
                "online": online_cameras,
                "offline": offline_cameras,
                "stopped": sum(1 for c in cameras if c.status == "STOPPED"),
            },
        },
        "zone_risk_distribution": [
            {"name": "Normal", "value": normal_zones, "color": "#22c55e"},
            {"name": "Warning", "value": warning_zones, "color": "#eab308"},
            {"name": "Critical/High", "value": critical_zones, "color": "#ef4444"},
        ],
        "density_series": history_series,
        "emergency_timeline": alert_timeline,
        "recent_notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "recipient": n.recipient_target,
                "subject": n.subject,
                "status": n.delivery_status,
                "error": n.error_message,
                "sent_at": n.sent_at.isoformat(),
            }
            for n in recent_notifs
        ],
        "cameras_live": [
            {
                "id": c.id,
                "camera_code": c.camera_code,
                "name": c.name,
                "location": loc_map.get(c.location_id, ""),
                "status": c.status,
                "is_monitoring": c.is_monitoring,
                "people_detected": live_by_cam.get(c.id, {}).get("people_detected", 0),
                "crowd_density_psm": live_by_cam.get(c.id, {}).get("crowd_density_psm", 0.0),
                "risk_level": live_by_cam.get(c.id, {}).get("risk_level", "NORMAL"),
                "last_updated": c.last_frame_at.isoformat() if c.last_frame_at else None,
            }
            for c in cameras
        ],
    }
